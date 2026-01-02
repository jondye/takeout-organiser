#!/usr/bin/env python3
"""
Google Takeout Photo Organizer
Extracts and processes photos and videos from Google Takeout archives.
"""

import argparse
import json
import sys
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Dict, List, Optional, Tuple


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


def scan_metadata_files(root_path: Path) -> Dict[Path, Optional[Path]]:
    """
    Scan for metadata JSON files and match them to their media files.

    Args:
        root_path: Root directory to scan

    Returns:
        Dictionary mapping media file paths to their metadata file paths.
        Media files without metadata will have None as the value.
    """
    # Find all .supplemental-metadata.json files
    metadata_files = list(root_path.rglob("*.supplemental-metadata.json"))

    # Build a mapping of media files to metadata files
    media_to_metadata: Dict[Path, Optional[Path]] = {}

    for metadata_file in metadata_files:
        # Remove the .supplemental-metadata.json extension to get the media filename
        media_name = metadata_file.name.replace(".supplemental-metadata.json", "")
        media_file = metadata_file.parent / media_name

        if media_file.exists():
            media_to_metadata[media_file] = metadata_file
        else:
            # Metadata file exists but no corresponding media file
            try:
                rel_path = str(metadata_file.relative_to(root_path))
                print(f"  Warning: Metadata without media: {rel_path}")
            except Exception:
                pass  # Skip if path can't be displayed

    return media_to_metadata


def print_metadata_report(
    root_path: Path, media_to_metadata: Dict[Path, Optional[Path]]
) -> None:
    """
    Print a report of metadata files found and matched.

    Args:
        root_path: Root directory being scanned
        media_to_metadata: Mapping of media files to metadata files
    """
    if not media_to_metadata:
        print("\n  No metadata files found.")
        return

    print(f"\n{'='*60}")
    print(f"Metadata Report")
    print(f"{'='*60}")
    print(f"  Media files with metadata: {len(media_to_metadata)}")

    # Analyze metadata to count files with GPS coordinates
    files_with_gps = []
    for media_file, metadata_file in media_to_metadata.items():
        if metadata_file:
            try:
                with open(metadata_file, "r", encoding="utf-8") as f:
                    metadata = json.load(f)
                    if "geoData" in metadata:
                        geo = metadata["geoData"]
                        if geo.get("latitude") != 0.0 or geo.get("longitude") != 0.0:
                            files_with_gps.append((media_file, metadata_file, metadata))
            except (json.JSONDecodeError, KeyError):
                pass

    print(f"  Files with GPS coordinates: {len(files_with_gps)}")

    # Display all metadata entries
    print(f"\nMetadata entries:")
    for media_file, metadata_file in media_to_metadata.items():
        if metadata_file:
            try:
                with open(metadata_file, "r", encoding="utf-8") as f:
                    metadata = json.load(f)

                try:
                    rel_media = str(media_file.relative_to(root_path))
                    print(f"\n  File: {rel_media}")
                except Exception:
                    print(f"\n  File: <path encoding issue>")

                if "photoTakenTime" in metadata:
                    taken_time = metadata["photoTakenTime"]["formatted"]
                    print(f"     Photo taken: {taken_time}")
                if "creationTime" in metadata:
                    creation_time = metadata["creationTime"]["formatted"]
                    print(f"     Created: {creation_time}")
                if "geoData" in metadata:
                    geo = metadata["geoData"]
                    if geo.get("latitude") != 0.0 or geo.get("longitude") != 0.0:
                        print(f"     Location: {geo['latitude']}, {geo['longitude']}")

            except (json.JSONDecodeError, KeyError) as e:
                print(f"  Warning: Error reading {metadata_file.name}: {e}")

    print(f"\n{'='*60}")


def extract_archives(source_path: Path, destination: Path, workers: int = 4) -> None:
    """
    Extract all ZIP files from source to destination.

    Args:
        source_path: Path to ZIP file or folder containing ZIP files
        destination: Destination folder for extracted files
        workers: Number of parallel workers for extraction
    """
    # Find ZIP files
    zip_files = find_zip_files(source_path)

    # Extract all ZIP files in parallel
    print(f"\nFound {len(zip_files)} ZIP file(s) to extract")
    print(f"Destination: {destination}")
    print(f"Using {workers} parallel workers\n")

    total_files = 0
    completed = 0

    with ThreadPoolExecutor(max_workers=workers) as executor:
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
                f"  [{completed}/{len(zip_files)}] Extracted {file_count} files from {zip_name}"
            )

    # Print extraction summary
    print(f"\n{'='*60}")
    print(f"Extraction complete!")
    print(f"  Total ZIP files processed: {len(zip_files)}")
    print(f"  Total files extracted: {total_files}")
    print(f"  Destination: {destination}")
    print(f"{'='*60}")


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
    parser.add_argument(
        "--skip-extraction",
        action="store_true",
        help="Skip extraction and only scan for metadata in destination folder",
    )

    args = parser.parse_args()

    # Create destination folder if it doesn't exist
    destination = Path(args.destination)
    destination.mkdir(parents=True, exist_ok=True)

    # Extraction phase
    if not args.skip_extraction:
        source_path = Path(args.source)
        extract_archives(source_path, destination, args.workers)
    else:
        print(f"\nSkipping extraction, scanning existing files in: {destination}")

    # Metadata scanning phase
    print(f"\nScanning for metadata files...")
    media_to_metadata = scan_metadata_files(destination)
    print_metadata_report(destination, media_to_metadata)


if __name__ == "__main__":
    main()
