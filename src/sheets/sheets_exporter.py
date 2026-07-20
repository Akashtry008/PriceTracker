"""High-level orchestrator for writing data to Google Sheets.

Reads normalized products and change events, formats them into rows,
writes to the appropriate worksheet tabs, and applies formatting.
"""

from __future__ import annotations

from loguru import logger

from src.models.change_event import ChangeEvent, EventType
from src.models.normalized_product import NormalizedProduct
from src.sheets.formatter import SheetsFormatter
from src.sheets.sheets_client import SheetsClient


class SheetsExporter:
    """Orchestrates writing product and event data to Google Sheets.

    Uses SheetsClient for API operations and SheetsFormatter for
    formatting rules. Contains business logic for data transformation
    but delegates all Google API calls to SheetsClient.

    Args:
        client: Initialized SheetsClient instance.
    """

    def __init__(self, client: SheetsClient) -> None:
        self._client = client
        self._formatter = SheetsFormatter()

    def export_products(
        self,
        products: list[NormalizedProduct],
        spreadsheet_title: str = "PriceTracker Dashboard",
        folder_id: str | None = None,
        spreadsheet_url: str | None = None,
    ) -> str:
        """Write normalized products to the 'Products' tab of a spreadsheet.

        Creates the spreadsheet if it does not exist. Clears and rewrites
        the Products tab on every call.

        Args:
            products: List of NormalizedProduct records.
            spreadsheet_title: Title for the spreadsheet.
            folder_id: Optional Google Drive folder ID.
            spreadsheet_url: Optional Google Sheets URL to open directly.

        Returns:
            URL of the spreadsheet.
        """
        if not products:
            logger.warning("No products to export to Google Sheets.")
            return ""

        spreadsheet = self._client.open_or_create_spreadsheet(
            spreadsheet_title, folder_id, spreadsheet_url=spreadsheet_url
        )
        worksheet = self._client.get_or_create_worksheet(
            spreadsheet, "Products"
        )
        self._client.clear_worksheet(worksheet)

        header_row = [SheetsFormatter.PRODUCTS_HEADERS]
        data_rows = [self._build_product_row(p) for p in products]

        self._client.update_worksheet(worksheet, header_row + data_rows)
        self._apply_product_formatting(worksheet, len(products))

        url = self._client.get_spreadsheet_url(spreadsheet)
        logger.info(
            "Exported {} products to Google Sheets: {}", len(products), url
        )
        return url

    def export_events(
        self,
        events: list[ChangeEvent],
        spreadsheet_title: str = "PriceTracker Dashboard",
        folder_id: str | None = None,
        spreadsheet_url: str | None = None,
    ) -> str:
        """Write change events to the 'Change Events' tab of a spreadsheet.

        Args:
            events: List of ChangeEvent records.
            spreadsheet_title: Title for the spreadsheet.
            folder_id: Optional Google Drive folder ID.
            spreadsheet_url: Optional Google Sheets URL to open directly.

        Returns:
            URL of the spreadsheet.
        """
        if not events:
            logger.warning("No events to export to Google Sheets.")
            return ""

        spreadsheet = self._client.open_or_create_spreadsheet(
            spreadsheet_title, folder_id, spreadsheet_url=spreadsheet_url
        )
        worksheet = self._client.get_or_create_worksheet(
            spreadsheet, "Change Events"
        )
        self._client.clear_worksheet(worksheet)

        header_row = [SheetsFormatter.EVENTS_HEADERS]
        data_rows = [self._build_event_row(e) for e in events]

        self._client.update_worksheet(worksheet, header_row + data_rows)
        self._apply_event_formatting(worksheet, events)

        url = self._client.get_spreadsheet_url(spreadsheet)
        logger.info(
            "Exported {} events to Google Sheets: {}", len(events), url
        )
        return url

    def export_summary(
        self,
        products: list[NormalizedProduct],
        events: list[ChangeEvent],
        run_id: int | None = None,
        spreadsheet_title: str = "PriceTracker Dashboard",
        folder_id: str | None = None,
        spreadsheet_url: str | None = None,
    ) -> str:
        """Write a summary dashboard to the 'Summary' tab.

        Args:
            products: NormalizedProduct records.
            events: ChangeEvent records.
            run_id: Optional pipeline run ID.
            spreadsheet_title: Title for the spreadsheet.
            folder_id: Optional Google Drive folder ID.
            spreadsheet_url: Optional Google Sheets URL to open directly.

        Returns:
            URL of the spreadsheet.
        """
        spreadsheet = self._client.open_or_create_spreadsheet(
            spreadsheet_title, folder_id, spreadsheet_url=spreadsheet_url
        )
        worksheet = self._client.get_or_create_worksheet(
            spreadsheet, "Summary"
        )
        self._client.clear_worksheet(worksheet)

        summary_rows = self._build_summary_rows(products, events, run_id)
        self._client.update_worksheet(worksheet, summary_rows)

        url = self._client.get_spreadsheet_url(spreadsheet)
        logger.info("Updated summary tab: {}", url)
        return url

    def export_all(
        self,
        products: list[NormalizedProduct],
        events: list[ChangeEvent],
        run_id: int | None = None,
        spreadsheet_title: str = "PriceTracker Dashboard",
        folder_id: str | None = None,
        spreadsheet_url: str | None = None,
    ) -> str:
        """Export products, events, and summary to a single spreadsheet.

        This is the main entry point for the sheets pipeline.

        Args:
            products: NormalizedProduct records.
            events: ChangeEvent records.
            run_id: Optional pipeline run ID.
            spreadsheet_title: Title for the spreadsheet.
            folder_id: Optional Google Drive folder ID.
            spreadsheet_url: Optional Google Sheets URL to open directly.

        Returns:
            URL of the spreadsheet.
        """
        spreadsheet = self._client.open_or_create_spreadsheet(
            spreadsheet_title, folder_id, spreadsheet_url=spreadsheet_url
        )

        # Products tab
        products_ws = self._client.get_or_create_worksheet(
            spreadsheet, "Products"
        )
        self._client.clear_worksheet(products_ws)
        if products:
            product_rows = [
                [SheetsFormatter.PRODUCTS_HEADERS]
                + [self._build_product_row(p) for p in products]
            ]
            self._client.update_worksheet(products_ws, product_rows[0] if product_rows else [])
            self._apply_product_formatting(products_ws, len(products))

        # Events tab
        events_ws = self._client.get_or_create_worksheet(
            spreadsheet, "Change Events"
        )
        self._client.clear_worksheet(events_ws)
        if events:
            event_rows = [
                [SheetsFormatter.EVENTS_HEADERS]
                + [self._build_event_row(e) for e in events]
            ]
            self._client.update_worksheet(events_ws, event_rows[0] if event_rows else [])
            self._apply_event_formatting(events_ws, events)

        # Summary tab
        summary_ws = self._client.get_or_create_worksheet(
            spreadsheet, "Summary"
        )
        self._client.clear_worksheet(summary_ws)
        summary = self._build_summary_rows(products, events, run_id)
        self._client.update_worksheet(summary_ws, summary)

        url = self._client.get_spreadsheet_url(spreadsheet)
        logger.info(
            "Full export complete: {} products, {} events -> {}",
            len(products),
            len(events),
            url,
        )
        return url

    def _build_product_row(self, product: NormalizedProduct) -> list[str]:
        """Build a flat row from a NormalizedProduct.

        Extracts per-marketplace prices and stock from the marketplaces list.

        Args:
            product: NormalizedProduct to serialize.

        Returns:
            List of string values for the spreadsheet row.
        """
        amazon_price: float | None = None
        flipkart_price: float | None = None
        amazon_stock = "N/A"
        flipkart_stock = "N/A"

        for ref in product.marketplaces:
            mp = ref.marketplace.lower()
            if "amazon" in mp:
                amazon_price = ref.selling_price
                amazon_stock = "In Stock" if ref.in_stock else "Out of Stock"
            elif "flipkart" in mp:
                flipkart_price = ref.selling_price
                flipkart_stock = "In Stock" if ref.in_stock else "Out of Stock"

        return SheetsFormatter.build_product_row(
            product, amazon_price, flipkart_price, amazon_stock, flipkart_stock
        )

    @staticmethod
    def _build_event_row(event: ChangeEvent) -> list[str]:
        """Build a flat row from a ChangeEvent.

        Args:
            event: ChangeEvent to serialize.

        Returns:
            List of string values for the spreadsheet row.
        """
        return SheetsFormatter.build_event_row(event)

    @staticmethod
    def _build_summary_rows(
        products: list[NormalizedProduct],
        events: list[ChangeEvent],
        run_id: int | None,
    ) -> list[list[str]]:
        """Build summary dashboard rows.

        Args:
            products: NormalizedProduct records.
            events: ChangeEvent records.
            run_id: Optional pipeline run ID.

        Returns:
            2D list: header + metric rows.
        """
        event_counts: dict[str, int] = {}
        for e in events:
            key = e.event_type.value
            event_counts[key] = event_counts.get(key, 0) + 1

        severity_counts: dict[str, int] = {}
        for e in events:
            key = e.severity.value
            severity_counts[key] = severity_counts.get(key, 0) + 1

        rows: list[list[str]] = [
            ["Metric", "Value"],
            ["Run ID", str(run_id) if run_id else "N/A"],
            ["Total Products", str(len(products))],
            ["Total Events", str(len(events))],
            ["", ""],
            ["Event Breakdown", ""],
        ]

        for event_type, count in sorted(event_counts.items()):
            rows.append([event_type, str(count)])

        rows.append(["", ""])
        rows.append(["Severity Breakdown", ""])
        for severity, count in sorted(severity_counts.items()):
            rows.append([severity, str(count)])

        return rows

    def _apply_product_formatting(
        self, worksheet: object, product_count: int
    ) -> None:
        """Apply formatting to the Products worksheet.

        Args:
            worksheet: gspread.Worksheet instance.
            product_count: Number of product rows (excluding header).
        """
        fmt = SheetsFormatter.header_format()
        self._client.format_worksheet(worksheet, [{"range": "A1:M1", **fmt}])

        self._client.set_column_widths(
            worksheet, SheetsFormatter.PRODUCTS_COLUMN_WIDTHS
        )

    def _apply_event_formatting(
        self, worksheet: object, events: list[ChangeEvent]
    ) -> None:
        """Apply conditional formatting to the Events worksheet.

        Colors rows by severity and highlights price changes.

        Args:
            worksheet: gspread.Worksheet instance.
            events: List of ChangeEvent records for conditional formatting.
        """
        fmt = SheetsFormatter.header_format()
        self._client.format_worksheet(worksheet, [{"range": "A1:I1", **fmt}])

        self._client.set_column_widths(
            worksheet, SheetsFormatter.EVENTS_COLUMN_WIDTHS
        )

        format_requests: list[dict] = []
        for idx, event in enumerate(events, start=2):
            sev_fmt = SheetsFormatter.severity_format(event.severity.value)
            format_requests.append({
                "range": f"H{idx}:H{idx}",
                **sev_fmt,
            })

            if event.event_type == EventType.PRICE_DROP:
                price_fmt = SheetsFormatter.price_drop_format()
                format_requests.append({
                    "range": f"D{idx}:F{idx}",
                    **price_fmt,
                })
            elif event.event_type == EventType.PRICE_INCREASE:
                price_fmt = SheetsFormatter.price_increase_format()
                format_requests.append({
                    "range": f"D{idx}:F{idx}",
                    **price_fmt,
                })

        if format_requests:
            self._client.format_worksheet(worksheet, format_requests)
