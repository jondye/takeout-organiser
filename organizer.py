#!/usr/bin/env python3
"""
Google Takeout Photo Organizer
Extracts and processes photos and videos from Google Takeout archives.
"""

import argparse
import sys
import zipfile
from pathlib import Path


def extract_zip(zip_path: Path, destination: Path) -> None:
    """
    Extract a ZIP file to the destination folder.
    
    Args:
        zip_path: Path to the ZIP file to extract
        destination: Destination folder for extracted files
    """
    print(f"Extracting {zip_path.name}...")
    print(f"Destination: {destination}")
    
    with zipfile.ZipFile(zip_path, 'r') as zip_ref:
        zip_ref.extractall(destination)
    
    print(f"Successfully extracted {zip_path.name}")


def main():
    """Main entry point for the organizer."""
    parser = argparse.ArgumentParser(
        description='Extract and organize Google Takeout photos and videos'
    )
    parser.add_argument(
        'source',
        help='ZIP file to extract'
    )
    parser.add_argument(
        'destination',
        help='Destination folder for extracted files'
    )
    
    args = parser.parse_args()
    
    # Validate source ZIP file
    zip_path = Path(args.source)
    if not zip_path.exists():
        print(f"Error: ZIP file not found: {zip_path}")
        sys.exit(1)
    
    if not zip_path.is_file():
        print(f"Error: Not a file: {zip_path}")
        sys.exit(1)
    
    # Create destination folder if it doesn't exist
    destination = Path(args.destination)
    destination.mkdir(parents=True, exist_ok=True)
    
    # Extract the ZIP file
    extract_zip(zip_path, destination)
    
    print("\nExtraction complete!")


if __name__ == '__main__':
    main()
