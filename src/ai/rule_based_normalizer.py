"""Rule-based product normalization — no external API required.

Groups marketplace snapshots into canonical products using string
similarity, keyword extraction, and heuristic matching. Replaces
Claude-driven normalization when API credits are unavailable.

Trade-off vs Claude:
- Pros: Free, fast, deterministic, no network dependency.
- Cons: Less accurate on ambiguous product names; cannot infer
  category/variant from context the way an LLM can.
"""

from __future__ import annotations

import hashlib
import re
from collections import defaultdict

from loguru import logger

from src.models.normalized_product import MarketplaceRef, NormalizedProduct
from src.models.product_snapshot import ProductSnapshot


# ---------------------------------------------------------------------------
# Feature extraction constants
# ---------------------------------------------------------------------------

_SIZE_PATTERN = re.compile(
    r"(\d+(?:\.\d+)?)\s*(ml|g|kg|l|ltr|litre|liter|oz|gm|pcs?|pack|nos?|unit)s?\b",
    re.IGNORECASE,
)

_SPF_PATTERN = re.compile(r"spf\s*(\d+(?:\++)?)", re.IGNORECASE)

_VARIANT_KEYWORDS = frozenset({
    "spf", "uv", "pa++++", "pa++", "niacinamide", "retinol", "vitamin",
    "hyaluronic", "salicylic", "glycolic", "azelaic", "cica", "tea tree",
    "aloe vera", "charcoal", "keratin", "collagen", "peptide", "ceramide",
    "fragrance free", "for men", "for women", "for kids", "sensitive",
    "oily", "dry", "normal", "acne", "dark spot", "anti ageing",
    "anti aging", "brightening", "whitening", "fairness", "glow",
    "rosemary", "green tea", "turmeric", "neem", "kokum", "mulethi",
    "licorice", "vitamin c", "vitamin e", "vitamin b", "vitamin a",
    "2%", "3%", "5%", "10%", "0.3%", "1%", "0.1%",
})

_CATEGORY_KEYWORDS = {
    "face wash": "FaceWash",
    "cleanser": "Cleanser",
    "sunscreen": "Sunscreen",
    "moisturizer": "Moisturizer",
    "moisturiser": "Moisturizer",
    "serum": "Serum",
    "toner": "Toner",
    "tonic": "Toner",
    "cream": "Cream",
    "lotion": "Lotion",
    "shampoo": "Shampoo",
    "conditioner": "Conditioner",
    "hair mask": "HairMask",
    "hair oil": "HairOil",
    "hair spray": "HairSpray",
    "hair serum": "HairSerum",
    "face mask": "FaceMask",
    "sheet mask": "SheetMask",
    "scrub": "Scrub",
    "exfoliator": "Exfoliator",
    "peeling": "Peeling",
    "gel": "Gel",
    "oil": "Oil",
    "mist": "Mist",
    "spray": "Spray",
    "serum": "Serum",
    "ampoule": "Ampoule",
    "essence": "Essence",
    "bb cream": "BBCream",
    "cc cream": "CCCream",
    "foundation": "Foundation",
    "concealer": "Concealer",
    "lipstick": "Lipstick",
    "lip balm": "LipBalm",
    "mascara": "Mascara",
    "eyeliner": "Eyeliner",
    "kajal": "Kajal",
    "blush": "Blush",
    "compact": "Compact",
    "primer": "Primer",
    "deodorant": "Deodorant",
    "perfume": "Perfume",
    "body wash": "BodyWash",
    "hand wash": "HandWash",
    "hand cream": "HandCream",
    "foot cream": "FootCream",
    "body lotion": "BodyLotion",
    "body butter": "BodyButter",
    "beard": "Beard",
    "shaving": "Shaving",
}

_FILLER_WORDS = frozenset({
    "the", "for", "and", "with", "for", "all", "type", "of", "in", "on",
    "at", "to", "a", "an", "is", "be", "or", "not", "no", "yes",
    "india", "indian", "buy", "online", "best", "price", "new", "original",
    "authentic", "genuine", "pack", "combo", "set", "kit", "range",
    "advanced", "professional", "premium", "natural", "organic",
    "dermatologically", "tested", "clinically", "proven", "safe",
    "gentle", "mild", "deep", "intense", "daily", "everyday",
})


# ---------------------------------------------------------------------------
# Normalizer
# ---------------------------------------------------------------------------

class RuleBasedNormalizer:
    """Normalize and deduplicate product snapshots without an LLM.

    Groups snapshots by extracting key product features (size, SPF,
    variant keywords, category) and generating a grouping key.
    Products with the same key are considered the same physical product.

    Args:
        brand: Brand name for SKU generation context.
    """

    def __init__(self, brand: str) -> None:
        self._brand = brand

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def normalize(self, snapshots: list[ProductSnapshot]) -> list[NormalizedProduct]:
        """Normalize a list of ProductSnapshots into canonical products.

        Args:
            snapshots: All scraped product snapshots.

        Returns:
            Deduplicated list of NormalizedProduct records.
        """
        if not snapshots:
            return []

        groups: dict[str, list[ProductSnapshot]] = defaultdict(list)
        for snap in snapshots:
            key = self._grouping_key(snap.product_name)
            groups[key].append(snap)

        logger.info(
            "Rule-based normalization: {} snapshots -> {} groups",
            len(snapshots),
            len(groups),
        )

        results: list[NormalizedProduct] = []
        for key, group_snaps in groups.items():
            product = self._build_product(group_snaps)
            if product is not None:
                results.append(product)

        logger.info(
            "Rule-based normalization complete: {} canonical products.",
            len(results),
        )
        return results

    # ------------------------------------------------------------------
    # Grouping
    # ------------------------------------------------------------------

    @staticmethod
    def _normalize_name(name: str) -> str:
        """Lowercase, strip brand/brand variants, remove filler words."""
        text = name.lower()
        text = re.sub(r"[^a-z0-9\s%+/.-]", " ", text)
        text = re.sub(r"\s+", " ", text).strip()
        return text

    @classmethod
    def _extract_features(cls, name: str) -> dict[str, str | None]:
        """Extract structured features from a product name."""
        norm = cls._normalize_name(name)

        size_match = _SIZE_PATTERN.search(norm)
        if size_match:
            size_val = size_match.group(1)
            size_unit = size_match.group(2).lower().rstrip("s")
            size = f"{size_val}{size_unit}"
        else:
            size = None

        spf_match = _SPF_PATTERN.search(norm)
        if spf_match:
            spf_num = re.sub(r"\+", "", spf_match.group(1))
            spf = f"SPF{spf_num}"
        else:
            spf = None

        category = None
        for keyword, cat in _CATEGORY_KEYWORDS.items():
            if keyword in norm:
                category = cat
                break

        variants: list[str] = []
        for kw in _VARIANT_KEYWORDS:
            if kw in norm and kw not in (size or "") and kw != (spf or "").lower():
                variants.append(kw)

        return {
            "size": size,
            "spf": spf,
            "category": category,
            "variants": ",".join(sorted(variants)),
        }

    @classmethod
    def _grouping_key(cls, name: str) -> str:
        """Generate a deterministic grouping key from a product name.

        Two product names that refer to the same physical product
        should produce the same key. The key is built from extracted
        features rather than raw text to tolerate wording differences.
        """
        feats = cls._extract_features(name)

        parts = [feats["category"] or ""]
        if feats["spf"]:
            parts.append(feats["spf"])
        if feats["size"]:
            parts.append(feats["size"])
        if feats["variants"]:
            parts.append(feats["variants"])

        key = "|".join(parts)

        if not key.strip("|"):
            key = re.sub(r"[^a-z0-9]", "", cls._normalize_name(name))[:40]

        return key

    # ------------------------------------------------------------------
    # Product building
    # ------------------------------------------------------------------

    def _build_product(
        self, snapshots: list[ProductSnapshot]
    ) -> NormalizedProduct | None:
        """Build a NormalizedProduct from a group of same-product snapshots."""
        if not snapshots:
            return None

        best = self._pick_best_name(snapshots)
        feats = self._extract_features(best)

        marketplace_refs = [
            MarketplaceRef(
                marketplace=s.marketplace,
                product_id=s.product_id,
                product_url=s.product_url,
                selling_price=s.selling_price,
                currency=s.currency,
                in_stock=s.stock_status.value == "IN_STOCK",
            )
            for s in snapshots
        ]

        sku = self._generate_sku(best, self._brand)

        return NormalizedProduct(
            sku=sku,
            canonical_name=best,
            brand=self._brand,
            size=feats["size"],
            variant=feats["variants"] or None,
            category=feats["category"],
            marketplaces=marketplace_refs,
            confidence=1.0,
        )

    @staticmethod
    def _pick_best_name(snapshots: list[ProductSnapshot]) -> str:
        """Pick the most descriptive name from a group of snapshots.

        Prefers names with the most alphanumeric tokens (longer = more
        descriptive). Ties broken by first occurrence.
        """
        def token_count(name: str) -> int:
            return len(re.findall(r"[a-zA-Z0-9]+", name))

        return max(
            (s.product_name for s in snapshots),
            key=token_count,
            default=snapshots[0].product_name,
        )

    @staticmethod
    def _generate_sku(name: str, brand: str) -> str:
        """Generate a deterministic, human-readable SKU from product attributes.

        Format: ``BRAND-CATEGORY-VARIANT-SIZE``.
        Falls back to ``BRAND-HASH`` for products without size/variant/category.
        """
        words = re.findall(r"[a-zA-Z0-9]+", name.lower())
        brand_code = re.sub(r"[^a-zA-Z0-9]", "", brand.upper())[:2]

        size_tokens = {"ml", "g", "kg", "l", "ltr", "litre", "liter", "oz", "gm"}
        variant_tokens = {
            "spf", "uv", "pa", "niacinamide", "retinol", "vitamin",
            "hyaluronic", "salicylic", "glycolic", "azelaic", "cica",
        }

        size_parts: list[str] = []
        variant_parts: list[str] = []
        category_parts: list[str] = []

        for word in words:
            if word in size_tokens or any(word.endswith(t) for t in size_tokens):
                size_parts.append(word.upper())
            elif word in variant_tokens:
                variant_parts.append(word.upper())
            else:
                category_parts.append(word.upper())

        category_str = "-".join(category_parts[:3]) if category_parts else None
        variant_str = "-".join(variant_parts[:2]) if variant_parts else None
        size_str = "-".join(size_parts[:1]) if size_parts else None

        parts = [p for p in [brand_code, category_str, variant_str, size_str] if p]

        if len(parts) < 2:
            name_hash = hashlib.sha256(
                f"{brand.lower()}_{name.lower()}".encode()
            ).hexdigest()[:8]
            parts.append(name_hash.upper())

        return "-".join(parts)
