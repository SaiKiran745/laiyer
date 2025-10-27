# scripts/seed_pdf_dir.py
import os
import sys
import requests

API = os.environ.get("LAIYER_API", "http://127.0.0.1:8000")

def main(pdf_dir: str):
    if not os.path.isdir(pdf_dir):
        print(f"ERR: not a directory: {pdf_dir}")
        sys.exit(1)

    pdfs = [f for f in os.listdir(pdf_dir) if f.lower().endswith(".pdf")]
    if not pdfs:
        print("No PDFs found.")
        return

    for name in pdfs:
        path = os.path.join(pdf_dir, name)
        title = os.path.splitext(name)[0].replace("_", " ")
        with open(path, "rb") as fh:
            files = {"file": (name, fh, "application/pdf")}
            data = {"title": title}
            r = requests.post(f"{API}/ingest/file", files=files, data=data, timeout=120)
            if r.ok:
                print(f"OK  {path}  -> {r.json()}")
            else:
                print(f"ERR {path}  -> {r.status_code}: {r.text}")

if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python scripts/seed_pdf_dir.py /absolute/path/to/folder")
        sys.exit(1)
    main(sys.argv[1])
