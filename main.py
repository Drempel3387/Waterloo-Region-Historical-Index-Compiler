# Index of Historical Society Annual Volumes

import pandas as pd
import requests
import pdfplumber

from io import BytesIO
from bs4 import BeautifulSoup
import re

URL = "https://www.whs.ca/online-index/"
REF_RE = re.compile(r"(\d+):\s*([\d,–\- ]+)")

# returns soup for main webpage
def get_soup(url:str):
    response = requests.get(url)
    soup = BeautifulSoup(response.content, "html.parser")

    return soup

def get_main_dataframe(soup):
    rows = []

    for p in soup.find_all("p"):
        links = p.find_all("a", href=True)

        # We only care about rows with at least 1 link (most have 2)
        if not links:
            continue

        text = p.get_text(strip=True)

        # Extract year (before the slash)
        if "/" in text:
            year = text.split("/")[0]
        else:
            continue

        text_url = links[0]["href"] if len(links) > 0 else None
        image_url = links[1]["href"] if len(links) > 1 else None

        rows.append({
            "year": year,
            "text_index_url": text_url,
            "image_index_url": image_url
        })

    return pd.DataFrame(rows)


def get_text(url) -> pd.DataFrame:
    response = requests.get(url)
    response.raise_for_status()

    rows = []

    with pdfplumber.open(BytesIO(response.content)) as pdf:
        parent_stack = []

        for pdf_page, page in enumerate(pdf.pages, start=1):
            text = page.extract_text(layout=True) or ""

            for raw_line in text.splitlines():
                if not raw_line.strip():
                    continue

                line = raw_line.strip()
                indent = len(raw_line) - len(raw_line.lstrip())

                # skip headers
                if line.startswith("Waterloo Historical Society"):
                    continue
                if "Text Index" in line:
                    continue
                if len(line) == 1 and line.isalpha() and line.isupper():
                    parent_stack.clear()
                    continue

                match = REF_RE.search(line)

                if match:
                    # remove parents that are not actually above this line's indent level
                    while parent_stack and indent <= parent_stack[-1]["indent"]:
                        parent_stack.pop()

                    name = line[:match.start()].strip().rstrip(",")
                    volume = match.group(1)
                    pages = match.group(2)

                    parent_index_name = (
                        " > ".join(parent["name"] for parent in parent_stack)
                        if parent_stack else None
                    )

                    page_numbers = [
                        p.strip()
                        for p in pages.split(",")
                        if p.strip()
                    ]

                    for page_number in page_numbers:
                        rows.append({
                            "name": name,
                            "parent_index_name": parent_index_name,
                            "volume": volume,
                            "page_number": page_number,
                            "pdf_page": pdf_page,
                            "source_url": url
                        })

                else:
                    # line with no page reference = possible parent heading
                    while parent_stack and indent <= parent_stack[-1]["indent"]:
                        parent_stack.pop()

                    parent_stack.append({
                        "name": line,
                        "indent": indent
                    })

    return pd.DataFrame(rows)

def get_image(url) -> pd.DataFrame:
    df = get_text(url)  # reuse your parser

    if df.empty:
        return df

    df["index_type"] = "image"
    return df


def iterate_text(df):
    text_dfs = []

    for text_url in df["text_index_url"].dropna():
        temp_df = get_text(text_url)
        text_dfs.append(temp_df)
        print(temp_df.to_string())

    if not text_dfs:
        return pd.DataFrame()

    text_df = pd.concat(text_dfs, ignore_index=True)

    text_df = text_df.sort_values(
        by=["name", "volume", "page_number"],
        ignore_index=True
    )

    return text_df

def iterate_image(df):
    image_dfs = []

    for image_url in df["image_index_url"].dropna():
        temp_df = get_image(image_url)
        if not temp_df.empty:
            image_dfs.append(temp_df)

    if not image_dfs:
        return pd.DataFrame()

    image_df = pd.concat(image_dfs, ignore_index=True)

    image_df = image_df.sort_values(
        by=["name", "volume", "page_number"],
        ignore_index=True
    )

    return image_df


soup = get_soup(URL)
main_data_frame = get_main_dataframe(soup)
text_df = iterate_text(main_data_frame)
image_df = iterate_image(main_data_frame)

text_df.to_csv("text_index.csv")
image_df.to_csv("image_index.csv")