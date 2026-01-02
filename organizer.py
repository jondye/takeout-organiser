#!/usr/bin/env python3
"""
Google Takeout Photo Organizer
Extracts and processes photos and videos from Google Takeout archives.
"""

import argparse
import sys
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import List, Tuple


def find_zip_files(source_path: Path) -> List[Path]:
    """
    Find all ZIP files in the given path.

    Args:
        source_path: Path to a ZIP file or folder containing ZIP files

    Returns:
        List of ZIP file paths
    """
    if source_path.is_file():
        if source_path.suffix.lower() == ".zip":
            return [source_path]
        else:
            print(f"Error: Not a ZIP file: {source_path}")
            sys.exit(1)
    elif source_path.is_dir():
        zip_files = sorted(source_path.glob("*.zip"))
        if not zip_files:
            print(f"Error: No ZIP files found in: {source_path}")
            sys.exit(1)
        return zip_files
    else:
        print(f"Error: Path not found: {source_path}")
        sys.exit(1)


def extract_zip(zip_path: Path, destination: Path) -> Tuple[str, int]:
    """
    Extract a ZIP file to the destination folder.

    Args:
        zip_path: Path to the ZIP file to extract
        destination: Destination folder for extracted files

    Returns:
        Tuple of (zip filename, number of files extracted)
    """
    with zipfile.ZipFile(zip_path, "r") as zip_ref:
        file_count = len(zip_ref.filelist)
        zip_ref.extractall(destination)

    return (zip_path.name, file_count)


def main():
    """Main entry point for the organizer."""
    parser = argparse.ArgumentParser(
        description="Extract and organize Google Takeout photos and videos"
    )
    parser.add_argument(
        "source", help="ZIP file or folder containing ZIP files to extract"
    )
    parser.add_argument("destination", help="Destination folder for extracted files")
    parser.add_argument(
        "--workers",
        type=int,
        default=4,
        help="Number of parallel extraction workers (default: 4)",
    )

    args = parser.parse_args()

    # Find ZIP files
    source_path = Path(args.source)
    zip_files = find_zip_files(source_path)

    # Create destination folder if it doesn't exist
    destination = Path(args.destination)
    destination.mkdir(parents=True, exist_ok=True)

    # Extract all ZIP files in parallel
    print(f"\nFound {len(zip_files)} ZIP file(s) to extract")
    print(f"Destination: {destination}")
    print(f"Using {args.workers} parallel workers\n")

    total_files = 0
    completed = 0

    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        # Submit all extraction tasks
        future_to_zip = {
            executor.submit(extract_zip, zip_file, destination): zip_file
            for zip_file in zip_files
        }

        # Process completed extractions as they finish
        for future in as_completed(future_to_zip):
            zip_name, file_count = future.result()
            completed += 1
            total_files += file_count
            print(
                f"  [{completed}/{len(zip_files)}] ✓ Extracted {file_count} files from {zip_name}"
            )

    # Print summary
    print(f"\n{'='*60}")
    print(f"  Total ZIP files processed: {len(zip_files)}")
    print(f"  Total files extracted: {total_files}")
    print(f"  Destination: {destination}")
    print(f"{'='*60}")


if __name__ == "__main__":
    main()
