#!/usr/bin/env python3
"""
Google Takeout Photo Organizer
Extracts and processes photos and videos from Google Takeout archives.
"""

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import ffmpeg  # type: ignore
from PIL import Image
from PIL.ExifTags import TAGS, GPS
from tqdm import tqdm

# Create lookup from EXIF tag names to their numeric IDs
EXIF_TAG_IDS = {name: tag_id for tag_id, name in TAGS.items()}

# GPS IFD tag
GPS_IFD_TAG = 0x8825

# Global verbose flag
VERBOSE = False


def decimal_to_dms(
    decimal: float,
) -> Tuple[Tuple[int, int], Tuple[int, int], Tuple[int, int]]:
    """
    Convert decimal degrees to degrees, minutes, seconds format for EXIF.

    Args:
        decimal: Decimal degrees (e.g., 52.414945)

    Returns:
        Tuple of ((degrees, 1), (minutes, 1), (seconds, 100))
        representing degrees/1, minutes/1, (seconds*100)/100
    """
    degrees = int(abs(decimal))
    minutes_decimal = (abs(decimal) - degrees) * 60
    minutes = int(minutes_decimal)
    seconds = (minutes_decimal - minutes) * 60
    # Store seconds as rational with denominator 100 for precision
    seconds_rational = int(round(seconds * 100))

    return ((degrees, 1), (minutes, 1), (seconds_rational, 100))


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
    Extract a ZIP file to the destination folder, excluding .trashed-* files.

    Args:
        zip_path: Path to the ZIP file to extract
        destination: Destination folder for extracted files

    Returns:
        Tuple of (zip filename, number of files extracted excluding trashed files)
    """
    with zipfile.ZipFile(zip_path, "r") as zip_ref:
        # Filter out .trashed-* files
        members_to_extract = [
            member
            for member in zip_ref.filelist
            if not Path(member.filename).name.startswith(".trashed-")
        ]

        # Extract only non-trashed files
        for member in members_to_extract:
            zip_ref.extract(member, destination)

        file_count = len(members_to_extract)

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
    orphaned_count = 0

    # Process metadata files with progress bar
    with tqdm(
        metadata_files,
        desc="Scanning metadata",
        unit="file",
        ncols=80,
        disable=len(metadata_files) == 0,
    ) as pbar:
        for metadata_file in pbar:
            # Remove the .supplemental-metadata.json extension to get the media filename
            media_name = metadata_file.name.replace(".supplemental-metadata.json", "")
            media_file = metadata_file.parent / media_name

            if media_file.exists():
                media_to_metadata[media_file] = metadata_file
                pbar.set_postfix_str(f"Matched: {len(media_to_metadata)}")
            else:
                # Metadata file exists but no corresponding media file
                orphaned_count += 1
                if VERBOSE:
                    try:
                        rel_path = str(metadata_file.relative_to(root_path))
                        print(f"\n  Warning: Metadata without media: {rel_path}")
                    except Exception:
                        pass  # Skip if path can't be displayed

    # Show summary of orphaned metadata files
    if orphaned_count > 0:
        print(
            f"\n  Warning: Found {orphaned_count} metadata file(s) without corresponding media files"
        )
        if not VERBOSE:
            print(f"           Use --verbose to see details")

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
    if not VERBOSE:
        return  # Skip detailed report unless verbose mode is enabled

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


def process_single_image(
    media_file: Path, metadata_file: Path, dry_run: bool = False
) -> Tuple[bool, Optional[List[str]]]:
    """
    Process a single image file to apply metadata.

    Args:
        media_file: Path to the image file
        metadata_file: Path to the metadata JSON file
        dry_run: If True, only preview changes without applying them

    Returns:
        Tuple of (metadata_applied, changes_list)
    """
    metadata_applied = False
    metadata_changes = []

    try:
        # Load metadata JSON
        with open(metadata_file, "r", encoding="utf-8") as f:
            metadata = json.load(f)

        # Try to read existing EXIF data
        image = Image.open(media_file)
        exif_data = image.getexif()

        # Apply photo taken time if missing
        if "photoTakenTime" in metadata:
            has_datetime_original = EXIF_TAG_IDS["DateTimeOriginal"] in exif_data
            if not has_datetime_original:
                timestamp = int(metadata["photoTakenTime"]["timestamp"])
                photo_taken = datetime.fromtimestamp(timestamp)
                new_datetime = photo_taken.strftime("%Y:%m:%d %H:%M:%S")
                if not dry_run:
                    exif_data[EXIF_TAG_IDS["DateTimeOriginal"]] = new_datetime
                    exif_data[EXIF_TAG_IDS["DateTime"]] = new_datetime
                metadata_changes.append(f"DateTimeOriginal: None -> {new_datetime}")
                metadata_applied = True

        # Apply description/caption if present and missing
        if metadata.get("description"):
            has_description = EXIF_TAG_IDS["ImageDescription"] in exif_data
            if not has_description:
                desc = metadata["description"]
                if not dry_run:
                    exif_data[EXIF_TAG_IDS["ImageDescription"]] = desc
                metadata_changes.append(f"Description: None -> '{desc[:50]}...'")
                metadata_applied = True

        # Apply GPS location if present and missing
        if "geoData" in metadata:
            geo = metadata["geoData"]
            lat = geo.get("latitude", 0.0)
            lon = geo.get("longitude", 0.0)
            alt = geo.get("altitude", 0.0)

            # Check if GPS data is valid (not 0,0)
            if lat != 0.0 or lon != 0.0:
                # Get or create GPS IFD
                gps_ifd = exif_data.get_ifd(GPS_IFD_TAG)

                # Check if GPS data already exists
                has_gps = GPS.GPSLatitude in gps_ifd

                if not has_gps:
                    if not dry_run:
                        # GPSLatitude and GPSLatitudeRef
                        gps_ifd[GPS.GPSLatitude] = decimal_to_dms(lat)
                        gps_ifd[GPS.GPSLatitudeRef] = "N" if lat >= 0 else "S"

                        # GPSLongitude and GPSLongitudeRef
                        gps_ifd[GPS.GPSLongitude] = decimal_to_dms(lon)
                        gps_ifd[GPS.GPSLongitudeRef] = "E" if lon >= 0 else "W"

                        # GPSAltitude and GPSAltitudeRef (if altitude is valid)
                        if alt > 0:
                            # Store altitude as rational
                            gps_ifd[GPS.GPSAltitude] = (
                                int(abs(alt) * 100),
                                100,
                            )
                            gps_ifd[GPS.GPSAltitudeRef] = (
                                0 if alt >= 0 else 1
                            )  # 0 = above sea level

                    gps_str = f"({lat:.6f}, {lon:.6f})"
                    if alt > 0:
                        gps_str += f" alt={alt:.1f}m"
                    metadata_changes.append(f"GPS: None -> {gps_str}")
                    metadata_applied = True

        if metadata_applied:
            if not dry_run:
                # Save the image with updated EXIF
                image.save(media_file, exif=exif_data)

                # Delete the .json file after successful metadata application
                try:
                    metadata_file.unlink()
                except Exception:
                    pass  # Non-fatal if we can't delete
            if VERBOSE:
                try:
                    if dry_run:
                        print(f"\n  [DRY RUN] Would update: {media_file.name}")
                    else:
                        print(f"\n  Updated: {media_file.name}")
                    for change in metadata_changes:
                        print(f"           {change}")
                except UnicodeEncodeError:
                    print(f"\n  Updated: <filename encoding issue>")

        image.close()
        return metadata_applied, metadata_changes

    except Exception as e:
        try:
            print(f"  Warning: Could not update {media_file.name}: {e}")
        except UnicodeEncodeError:
            print(f"  Warning: Could not update file: {e}")
        return False, None


def apply_metadata_to_images(
    media_to_metadata: Dict[Path, Optional[Path]],
    dry_run: bool = False,
    workers: int = 4,
) -> Tuple[int, int]:
    """
    Apply metadata from JSON files to image files where EXIF data is missing.

    Args:
        media_to_metadata: Mapping of media files to their metadata files
        dry_run: If True, only preview changes without applying them
        workers: Number of parallel workers

    Returns:
        Tuple of (images_checked, images_updated)
    """
    image_extensions = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".tiff"}
    images_checked = 0
    images_updated = 0

    # Filter for images only
    image_items = [
        (media_file, metadata_file)
        for media_file, metadata_file in media_to_metadata.items()
        if metadata_file and media_file.suffix.lower() in image_extensions
    ]

    # Process images in parallel with progress bar
    with ThreadPoolExecutor(max_workers=workers) as executor:
        # Submit all image processing tasks
        future_to_image = {
            executor.submit(process_single_image, media_file, metadata_file, dry_run): (
                media_file,
                metadata_file,
            )
            for media_file, metadata_file in image_items
        }

        # Process results as they complete
        with tqdm(
            total=len(image_items),
            desc="Processing images",
            unit="file",
            ncols=80,
            disable=len(image_items) == 0,
        ) as pbar:
            for future in as_completed(future_to_image):
                images_checked += 1
                try:
                    metadata_applied, _ = future.result()
                    if metadata_applied:
                        images_updated += 1
                        pbar.set_postfix_str(f"Updated: {images_updated}")
                except Exception as e:
                    media_file, _ = future_to_image[future]
                    try:
                        print(f"  Warning: Error processing {media_file.name}: {e}")
                    except UnicodeEncodeError:
                        print(f"  Warning: Error processing file: {e}")
                pbar.update(1)

    return images_checked, images_updated


def timestamp_to_iso8601(timestamp_str: str) -> str:
    """
    Convert Unix timestamp to ISO 8601 format for video metadata.

    Args:
        timestamp_str: Unix timestamp as string (e.g., "1356725908")

    Returns:
        ISO 8601 formatted datetime string (e.g., "2012-12-28T20:18:28.000000Z")
    """
    timestamp = int(timestamp_str)
    dt = datetime.fromtimestamp(timestamp, tz=timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%S.000000Z")


def decimal_gps_to_iso6709(latitude: float, longitude: float) -> str:
    """
    Convert decimal GPS coordinates to ISO 6709 format for video metadata.

    Args:
        latitude: Decimal latitude (e.g., 52.414945)
        longitude: Decimal longitude (e.g., 12.5665317)

    Returns:
        ISO 6709 formatted string (e.g., "+52.4149+012.5665/")
    """
    # Format: ±DD.DDDD±DDD.DDDD/
    # Latitude: -90 to +90, Longitude: -180 to +180
    lat_sign = "+" if latitude >= 0 else ""
    lon_sign = "+" if longitude >= 0 else ""
    return f"{lat_sign}{latitude:.4f}{lon_sign}{longitude:+.4f}/"


def process_single_video(
    media_file: Path, metadata_file: Path, dry_run: bool
) -> Tuple[Path, bool, Optional[str]]:
    """Process a single video file with metadata.

    Args:
        media_file: Path to the video file
        metadata_file: Path to the metadata file
        dry_run: If True, only report what would be done without making changes

    Returns:
        Tuple of (media_file, updated, error_message)
        - media_file: The path that was processed
        - updated: True if metadata was applied
        - error_message: Error message if processing failed, None otherwise
    """
    try:
        # Load metadata JSON
        with open(metadata_file, "r", encoding="utf-8") as f:
            metadata = json.load(f)

        # Check what metadata to apply
        metadata_to_apply = {}

        # 1. Creation time (from photoTakenTime)
        if "photoTakenTime" in metadata:
            timestamp = metadata["photoTakenTime"]["timestamp"]
            metadata_to_apply["creation_time"] = timestamp_to_iso8601(timestamp)

        # 2. GPS location (if coordinates are non-zero)
        if "geoData" in metadata:
            geo = metadata["geoData"]
            lat = geo.get("latitude", 0.0)
            lon = geo.get("longitude", 0.0)
            if lat != 0.0 or lon != 0.0:
                metadata_to_apply["location"] = decimal_gps_to_iso6709(lat, lon)

        # 3. Description/comment (if not empty)
        if "description" in metadata and metadata["description"].strip():
            metadata_to_apply["comment"] = metadata["description"]

        # Only proceed if we have metadata to apply
        if not metadata_to_apply:
            return (media_file, False, None)

        # Read existing video metadata to check what's missing
        try:
            probe = ffmpeg.probe(str(media_file))
            format_tags = probe.get("format", {}).get("tags", {})

            # Check if creation_time already exists
            if "creation_time" in format_tags and "creation_time" in metadata_to_apply:
                del metadata_to_apply["creation_time"]

            # Check if location already exists
            if (
                any(k in format_tags for k in ["location", "location-eng"])
                and "location" in metadata_to_apply
            ):
                del metadata_to_apply["location"]

            # Check if comment already exists
            if "comment" in format_tags and "comment" in metadata_to_apply:
                del metadata_to_apply["comment"]

        except ffmpeg.Error:
            # If we can't probe, skip the check and try to apply
            pass

        # Apply metadata if we still have any to apply
        if not metadata_to_apply:
            return (media_file, False, None)

        if dry_run:
            # In dry-run mode, just report what would be changed
            if VERBOSE:
                try:
                    for key, value in metadata_to_apply.items():
                        # Format the value for display
                        display_value = value
                        if key == "creation_time":
                            display_value = f"{value[:19]} UTC"
                        elif len(value) > 50:
                            display_value = f"{value[:50]}..."
                except UnicodeEncodeError:
                    pass
            return (media_file, True, None)
        else:
            # Create a temporary file for the updated video
            temp_fd, temp_path = tempfile.mkstemp(
                suffix=media_file.suffix, dir=media_file.parent
            )
            # Close the file descriptor immediately
            import os

            os.close(temp_fd)

            try:
                # Build ffmpeg command with metadata
                input_stream = ffmpeg.input(str(media_file))

                # Build output arguments
                output_args = {
                    "c": "copy",  # Copy without re-encoding
                    "map_metadata": "0",  # Keep existing metadata
                }

                # Add metadata using indexed format (metadata:g:0, metadata:g:1, etc.)
                # This ensures metadata appears before the output filename
                for idx, (key, value) in enumerate(metadata_to_apply.items()):
                    output_args[f"metadata:g:{idx}"] = f"{key}={value}"

                # Run ffmpeg
                output_stream = input_stream.output(temp_path, **output_args)
                output_stream.run(overwrite_output=True, quiet=True)

                # Replace original file with updated file
                shutil.move(temp_path, media_file)

                if VERBOSE:
                    try:
                        meta_keys = ", ".join(metadata_to_apply.keys())
                    except UnicodeEncodeError:
                        pass

                # Delete the .json file after successful metadata application
                try:
                    metadata_file.unlink()
                except Exception:
                    pass  # Non-fatal if we can't delete

                return (media_file, True, None)

            finally:
                # Clean up temp file if it still exists
                try:
                    Path(temp_path).unlink(missing_ok=True)
                except Exception:
                    pass

    except Exception as e:
        return (media_file, False, str(e))


def apply_metadata_to_videos(
    media_to_metadata: Dict[Path, Optional[Path]],
    dry_run: bool = False,
    workers: int = 4,
) -> Tuple[int, int]:
    """
    Apply metadata from JSON files to video files where metadata is missing.

    Args:
        media_to_metadata: Mapping of media files to their metadata files
        dry_run: If True, only preview changes without applying them
        workers: Number of parallel workers to use

    Returns:
        Tuple of (videos_checked, videos_updated)
    """
    video_extensions = {".mp4", ".mov", ".avi", ".m4v", ".mkv"}
    videos_checked = 0
    videos_updated = 0

    # Filter for videos only
    video_items = [
        (media_file, metadata_file)
        for media_file, metadata_file in media_to_metadata.items()
        if metadata_file and media_file.suffix.lower() in video_extensions
    ]

    # Process videos in parallel with progress bar
    with ThreadPoolExecutor(max_workers=workers) as executor:
        # Submit all tasks
        futures = [
            executor.submit(process_single_video, media_file, metadata_file, dry_run)
            for media_file, metadata_file in video_items
        ]

        # Process results as they complete
        with tqdm(
            total=len(video_items),
            desc="Processing videos",
            unit="file",
            ncols=80,
            disable=len(video_items) == 0,
        ) as pbar:
            for future in as_completed(futures):
                pbar.update(1)
                videos_checked += 1

                try:
                    media_file, updated, error = future.result()

                    if error:
                        if VERBOSE:
                            try:
                                print(
                                    f"\n  Error processing {media_file.name}: {error}"
                                )
                            except UnicodeEncodeError:
                                print(
                                    f"\n  Error processing <filename encoding issue>: {error}"
                                )
                    elif updated:
                        videos_updated += 1
                        pbar.set_postfix_str(f"Updated: {videos_updated}")

                except Exception as e:
                    if VERBOSE:
                        print(f"\n  Unexpected error: {e}")

    return videos_checked, videos_updated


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

        # Process completed extractions as they finish with progress bar
        with tqdm(
            total=len(zip_files),
            desc="Extracting ZIPs",
            unit="file",
            ncols=80,
        ) as pbar:
            for future in as_completed(future_to_zip):
                zip_name, file_count = future.result()
                completed += 1
                total_files += file_count
                pbar.set_postfix_str(f"{zip_name}: {file_count} files")
                pbar.update(1)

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
    parser.add_argument(
        "--apply-metadata",
        action="store_true",
        help="Apply metadata to images from JSON files",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview metadata changes without applying them (requires --apply-metadata)",
    )
    parser.add_argument(
        "--verbose",
        "-v",
        action="store_true",
        help="Show detailed output including individual file updates and metadata report",
    )

    args = parser.parse_args()

    # Set global verbose flag
    global VERBOSE
    VERBOSE = args.verbose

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
    media_to_metadata = scan_metadata_files(destination)
    print(
        f"\nFound {len(media_to_metadata)} media file(s) with metadata in {destination}"
    )

    # Display metadata report only in verbose mode
    if VERBOSE:
        print_metadata_report(destination, media_to_metadata)

    # Metadata application phase
    if args.apply_metadata:
        mode_str = "[DRY RUN] " if args.dry_run else ""
        print(f"\n{'='*60}")
        print(f"{mode_str}Applying metadata to images...")
        print(f"{'='*60}")
        images_checked, images_updated = apply_metadata_to_images(
            media_to_metadata, dry_run=args.dry_run, workers=args.workers
        )
        print(f"\n  Images checked: {images_checked}")
        print(
            f"  Images {'would be ' if args.dry_run else ''}updated: {images_updated}"
        )

        print(f"\n{'='*60}")
        print(f"{mode_str}Applying metadata to videos...")
        print(f"{'='*60}")
        videos_checked, videos_updated = apply_metadata_to_videos(
            media_to_metadata, dry_run=args.dry_run, workers=args.workers
        )
        print(f"\n  Videos checked: {videos_checked}")
        print(
            f"  Videos {'would be ' if args.dry_run else ''}updated: {videos_updated}"
        )

        print(f"\n{'='*60}")
        if args.dry_run:
            print(f"Dry run complete! No files were modified.")
            print(
                f"  Total media that would be checked: {images_checked + videos_checked}"
            )
            print(
                f"  Total media that would be updated: {images_updated + videos_updated}"
            )
        else:
            print(f"Metadata application complete!")
            print(f"  Total media checked: {images_checked + videos_checked}")
            print(f"  Total media updated: {images_updated + videos_updated}")
        print(f"{'='*60}")


if __name__ == "__main__":
    main()
