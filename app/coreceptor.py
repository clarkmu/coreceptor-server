import sys
import time
import traceback
from io import StringIO
from pathlib import Path
from Bio.SeqIO import parse as SeqIO_parse
from playwright.sync_api import sync_playwright
import traceback
from datetime import datetime

UNIQUE_SEQ_ID = "XiaoBao"
DUMMY_SEQ = f""">{UNIQUE_SEQ_ID}
AAATTAACCCCGATCTGTGTTACTTTAAATTGCACTGATGATTGGAATACTACTAATGGGAATACTACCAATGGGAATGCTAATAATACCACTGGTAATAGTTTGGAAAGAGAAAAAGGAGAAATAAAGAAATGCTCTTTCAATATCACCACAAGCATAAAAGAAAAGAAAAAAGACTATGCATTCTTTTATAAGCTTGATATAGTACAAATAGATGATAGTGATAATAATAGTAATAGTTATAGGTTGATAAATTGTAACACCTAGTACAGTACAATGTACACATGGAATTAAGCCAGTAGTGTCCACTCAACTGCTGCTAAATGGCAGCCTAGCAGAAGAAGAGATAGTGATTAGATCTGACAATTTCTCGGACAATGCTAAAAACATAATAGTGCAGCTGAAGGAACCCATAGAAATTATTTGTATAAGACCCCATAACAATACAAGAAAAAGTATACATATGGGACCAGGAAAGCCTTTTTTGCAACAGGAGACGTAATAGGAGACATAAGACAA"""

def ease_off_retry(attempt):
    time.sleep(5 * attempt)

class Geno2Pheno:
    def __init__(self, input_file):
        self.input_file = input_file
        self.results = []

    def read_fasta(self):
        seqs = []
        try:
            with open(self.input_file, "r") as f:
                seqs = list(SeqIO_parse(f, "fasta"))
        except Exception as e:
            print(f"[ERROR] Failed to read FASTA: {e}")
            traceback.print_exc()
        return list(seqs)

    def fetch_results(self, txt_field, page):
        try:
            print("Navigating to Geno2Pheno...")
            page.goto("https://coreceptor.geno2pheno.org/", timeout=60000, wait_until="networkidle")

            print("Selecting CXCR4 threshold...")
            page.wait_for_selector('select[name="slev_cxcr4"]', timeout=10000)
            page.select_option('select[name="slev_cxcr4"]', value='8')

            print("Filling in V3 sequence...")
            page.wait_for_selector('textarea[name="v3seq"]', timeout=10000)
            page.fill('textarea[name="v3seq"]', txt_field)

            print("Submitting the form...")
            page.wait_for_selector('input[name="go"][value="Go"]', timeout=10000)
            with page.expect_navigation(wait_until="networkidle", timeout=30000):
                page.click('input[name="go"][value="Go"]')

            # Check for error banners or empty responses
            html = page.content()
            if "An error occurred" in html or "No sequences" in html:
                return {"success": False, "error": "Geno2Pheno returned an error or no results."}

            print("Waiting for results table...")
            page.wait_for_selector('//center/following-sibling::table[1]', timeout=60000)
            table = page.locator('//center/following-sibling::table[1]')

            print("Extracting results...")
            rows = table.locator("tr").all()
            if len(rows) < 2:
                return {"success": False, "error": "No data rows found in result table."}

            lines = []
            for row in rows[1:]:  # skip header
                cells = row.locator("td").all()[1:]  # skip first column
                texts = [cell.inner_text().strip() for cell in cells]
                line = ",".join(texts)
                if UNIQUE_SEQ_ID not in line:
                    lines.append(line)

            return {"success": True, "data": lines}

        except Exception as e:
            print("Exception in fetch_results:", traceback.format_exc())

            try:
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                error_filename = f"error_{timestamp}"
                error_png_path = str(Path(self.input_file).parent / f"{error_filename}.png")
                page.screenshot(path=error_png_path)
                error_html_path = str(Path(self.input_file).parent / f"{error_filename}.html")
                with open(error_html_path, "w") as f:
                    f.write(page.content())
            except:
                pass  # fallback if page is already closed

            return {"success": False, "error": traceback.format_exc()}

    def process_group(self, group, page, attempt=1):
        txt_field = ''.join(f'>{seq.id}\n{seq.seq}\n' for seq in group)
        result = self.fetch_results(txt_field, page)
        if not result["success"] and attempt < 3:
            ease_off_retry(attempt)
            self.process_group(group, page, attempt + 1)
        elif not result["success"]:
            for seq in group:
                self.results.append(f"{seq.id}: Network Error")
        else:
            self.results += result["data"]

    def process(self):
        seqs = self.read_fasta()

        print(f"Processing {len(seqs)} sequences from file {self.input_file}.")

        if not seqs or len(seqs) == 0:
            out_file = Path(self.input_file).with_suffix(".error")
            with open(out_file, 'w') as f:
                f.write("No valid sequences found in the input file.\n")
            return

        grouped = [seqs[i:i + 25] for i in range(0, len(seqs), 25)]

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context()
            page = context.new_page()

            time.sleep(5)  # Wait for browser to stabilize
            for group in grouped:
                if len(group) == 1:
                    dummy = list(SeqIO_parse(StringIO(DUMMY_SEQ), "fasta"))[0]
                    group.append(dummy)
                self.process_group(group, page)

            browser.close()

        out_file = Path(self.input_file).with_suffix(".csv")

        with open(out_file, 'w') as f:
            f.write("HEADER,V3-LOOP,SUBTYPE,FPR,PERCENTILE,COMMENT\n")
            f.write('\n'.join(self.results))

if __name__ == "__main__":
    _, input_file = sys.argv
    Geno2Pheno(input_file).process()