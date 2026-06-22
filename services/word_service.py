import os

from docx import Document
from docx.shared import RGBColor, Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH

COLOR_BLUE = RGBColor(0x00, 0x70, 0xC0)
COLOR_GREEN = RGBColor(0x00, 0xB0, 0x50)
COLOR_RED = RGBColor(0xC0, 0x00, 0x00)

FONT_NAME = "Sitka Display"
FONT_SIZE = Pt(8)

class WordService:

    def __init__(self, template_path): 
        self.document = Document(template_path) 

    def save(self, path):
        directory = os.path.dirname(path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        self.document.save(path)

    # --------------------------------------------------
    # INTERNAL HELPERS
    # --------------------------------------------------

    def _iter_paragraphs(self):
        for p in self.document.paragraphs:
            yield p
        for table in self.document.tables:
            for row in table.rows:
                for cell in row.cells:
                    for p in cell.paragraphs:
                        yield p

    def _apply_style(self, run, color=None):
        run.font.name = FONT_NAME
        run.font.size = FONT_SIZE
        run.font.bold = False
        if color:
            run.font.color.rgb = color

    def _replace_placeholder(self, placeholder, text, color=None):
        found = False
        for paragraph in self._iter_paragraphs():
            full_text = "".join(run.text for run in paragraph.runs)
            if placeholder not in full_text:
                continue

            found = True
            
            # Find the position of the placeholder
            placeholder_pos = full_text.find(placeholder)
            before = full_text[:placeholder_pos]
            after = full_text[placeholder_pos + len(placeholder):]
            
            # Clear paragraph and set alignment
            paragraph.clear()
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER

            # Add text before placeholder
            if before:
                run_before = paragraph.add_run(before)
                self._apply_style(run_before)

            # Add replacement text
            run_value = paragraph.add_run(text)
            self._apply_style(run_value, color)

            # Add text after placeholder
            if after:
                run_after = paragraph.add_run(after)
                self._apply_style(run_after)
            
            break  # Stop after finding and replacing the first occurrence

    # --------------------------------------------------
    # DATE
    # --------------------------------------------------

    def replace_date(self, date_str):
        self._replace_placeholder("{{DATE}}", date_str)

    # --------------------------------------------------
    # TABLE 1
    # --------------------------------------------------

    def fill_table_1(self, data):
        # Check if dataframes are empty
        if data["most_active"].empty or data["best"].empty or data["worst"].empty:
            print("Warning: Some dataframes are empty, skipping table 1 fill")
            return
        
        for i in range(min(5, len(data["most_active"]), len(data["best"]), len(data["worst"]))):
            # Most Active
            if i < len(data["most_active"]):
                self._replace_placeholder(
                    f"{{{{MOST ACTIVE STOCK {i+1}}}}}",
                    data["most_active"].iloc[i]["name"]
                )

                self._replace_placeholder(
                    f"{{{{MAS MULTIPLE {i+1}}}}}",
                    f'{data["most_active"].iloc[i]["volume_multiple"]:.2f}x',
                    COLOR_BLUE
                )

            # Best Performer
            if i < len(data["best"]):
                self._replace_placeholder(
                    f"{{{{BEST PERFORMER {i+1}}}}}",
                    data["best"].iloc[i]["name"]
                )

                self._replace_placeholder(
                    f"{{{{INCREASE {i+1}}}}}",
                    f'+{data["best"].iloc[i]["variation"]*100:.2f}%',
                    COLOR_GREEN
                )

            # Worst Performer
            if i < len(data["worst"]):
                self._replace_placeholder(
                    f"{{{{WORST PERFORMER {i+1}}}}}",
                    data["worst"].iloc[i]["name"]
                )

                self._replace_placeholder(
                    f"{{{{DECREASE {i+1}}}}}",
                    f'{data["worst"].iloc[i]["variation"]*100:.2f}%',
                    COLOR_RED
                )

    # --------------------------------------------------
    # STANDALONE INDEX  ({{KEY}} level + {{MVTKEY}} % change)
    # --------------------------------------------------

    def fill_index(self, key, row):
        """Fill a single index: {{KEY}} = level, {{MVTKEY}} = daily % change
        (green up / red down). e.g. key='SP500' -> {{SP500}} / {{MVTSP500}}."""
        spot_placeholder = f"{{{{{key}}}}}"
        mvt_placeholder = f"{{{{MVT{key}}}}}"

        if row is None:
            self._replace_placeholder(spot_placeholder, "-")
            self._replace_placeholder(mvt_placeholder, "-")
            return

        self._replace_placeholder(
            spot_placeholder,
            f"{row['close']:,.2f}".replace(",", " ")
        )

        variation = row["variation"]
        if variation is None:
            self._replace_placeholder(mvt_placeholder, "-")
        elif variation > 0:
            self._replace_placeholder(mvt_placeholder, f"+{variation*100:.2f}%", COLOR_GREEN)
        else:
            self._replace_placeholder(mvt_placeholder, f"{variation*100:.2f}%", COLOR_RED)

    # --------------------------------------------------
    # 10Y BONDS (Boursorama)
    # --------------------------------------------------

    def fill_bonds(self, bond_data):
        """Fill {{10XX}} (spot yield) and {{MVT10XX}} (daily move in BP) for each
        country key (US/FR/DE/IT). Variation is green when up, red when down."""
        for key, data in bond_data.items():
            spot_placeholder = f"{{{{10{key}}}}}"
            mvt_placeholder = f"{{{{MVT10{key}}}}}"

            if data is None:
                self._replace_placeholder(spot_placeholder, "-")
                self._replace_placeholder(mvt_placeholder, "-")
                continue

            self._replace_placeholder(spot_placeholder, f"{data['spot']:.2f}%")

            bp = data["variation_bp"]
            if bp > 0:
                self._replace_placeholder(mvt_placeholder, f"+{bp:.1f} BP", COLOR_GREEN)
            elif bp < 0:
                self._replace_placeholder(mvt_placeholder, f"{bp:.1f} BP", COLOR_RED)
            else:
                self._replace_placeholder(mvt_placeholder, "0.0 BP")

    # --------------------------------------------------
    # TABLE 2 & 3
    # --------------------------------------------------

    def fill_table_2(self, data):
        self._fill_market_tables(data, table_num=2, start_mvt_index=1)

    def fill_table_3(self, data):
        self._fill_market_tables(data, table_num=3, start_mvt_index=10)

    def _fill_market_tables(self, data, table_num, start_mvt_index):
        for i, row in enumerate(data):
            # Fill price placeholder: T2_1, T2_2, ... or T3_1, T3_2, ...
            price_placeholder = f"{{{{T{table_num}_{i+1}}}}}"
            self._replace_placeholder(
                price_placeholder,
                f"€ {row['close']:,.2f}".replace(",", " ")
            )

            # Fill variation placeholder: MVT1, MVT2, ... or MVT10, MVT11, ...
            mvt_index = start_mvt_index + i
            mvt_placeholder = f"{{{{MVT{mvt_index}}}}}"
            
            if row["variation"] is None:
                self._replace_placeholder(mvt_placeholder, "-")
            elif row["variation"] > 0:
                self._replace_placeholder(
                    mvt_placeholder,
                    f'+{row["variation"]*100:.2f}%',
                    COLOR_GREEN
                )
            else:
                self._replace_placeholder(
                    mvt_placeholder,
                    f'{row["variation"]*100:.2f}%',
                    COLOR_RED
                )