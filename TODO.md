# Project TODO List

## Implementation Strategy

This project is implemented in vertical slices. Each slice delivers a complete, runnable feature that builds on the previous slice.

---

## Slice 1: Basic ZIP Extraction ✅ COMPLETE
**Goal:** Extract a single ZIP file to a destination folder

- [x] Create basic Python script structure
- [x] Add command-line argument for source ZIP file
- [x] Add command-line argument for destination folder
- [x] Extract ZIP file to destination
- [x] Test with one takeout ZIP file

**Runnable:** `python organizer.py <zip-file> <destination>`

---

## Slice 2: Multiple ZIP Files with Folder Merging ✅ COMPLETE
**Goal:** Extract multiple ZIP files, merging duplicate folders

- [x] Accept multiple ZIP files or folder containing ZIPs
- [x] Extract all ZIPs to same destination (folders merge automatically)
- [x] Print summary of extracted files
- [x] Test with multiple takeout ZIPs

**Runnable:** `python organizer.py <zip-folder> <destination>`

---

## Slice 3: Metadata Reading and Matching ✅ COMPLETE
**Goal:** Identify metadata files and their corresponding media files

- [x] Scan extracted files for `.supplemental-metadata.json` files
- [x] Parse JSON metadata files
- [x] Match metadata files to media files (remove `.supplemental-metadata.json` extension)
- [x] Print report of matched files
- [x] Test metadata file detection

**Runnable:** `python organizer.py <zip-folder> <destination>` (shows metadata report)

---

## Slice 4: Metadata Application to Images ✅ COMPLETE
**Goal:** Apply metadata from JSON to image files

- [x] Install Pillow or similar library for EXIF handling
- [x] Read EXIF data from image files
- [x] Check if photoTakenTime is missing in EXIF
- [x] Write photoTakenTime from JSON to image EXIF DateTimeOriginal (tag 36867)
- [x] Write description/caption to ImageDescription (tag 270)
- [x] Write GPS location data (latitude, longitude, altitude) to GPS IFD (tag 0x8825)
- [x] Convert decimal coordinates to DMS (degrees/minutes/seconds) format for EXIF
- [x] Print report of updated images
- [x] Test with sample images and verify GPS accuracy (~10cm precision)

**Runnable:** `python organizer.py <zip-folder> <destination> --apply-metadata` (extracts and updates images with timestamps, descriptions, and GPS location)

---

## Slice 5: Metadata Application to Videos ✅ COMPLETE
**Goal:** Apply metadata from JSON to video files

- [x] Install ffmpeg-python for video metadata manipulation
- [x] Create timestamp_to_iso8601() to convert Unix timestamps to ISO 8601 format
- [x] Create decimal_gps_to_iso6709() to convert GPS to ISO 6709 format
- [x] Read existing video metadata using ffmpeg.probe()
- [x] Check if creation_time, location, or comment metadata is missing
- [x] Write creation_time from photoTakenTime to video metadata
- [x] Write GPS location (ISO 6709 format) if coordinates are non-zero
- [x] Write description as comment metadata if not empty
- [x] Use ffmpeg with -c copy to avoid re-encoding (fast, lossless)
- [x] Print report of updated videos
- [x] Test with sample videos (45 of 69 videos updated successfully)

**Metadata Applied to Videos:**
- ⭐ **creation_time** (from photoTakenTime) - When video was recorded (ISO 8601 format)
- 🌍 **location** (from geoData) - GPS coordinates in ISO 6709 format (e.g., "+52.4149+012.5665/")
- 📝 **comment** (from description) - User-provided caption

**Runnable:** `python organizer.py <zip-folder> <destination> --apply-metadata` (extracts and updates all images and videos)

---

## Slice 6: Dry-Run Mode ✅ COMPLETE
**Goal:** Preview metadata changes without applying them

- [x] Add `--dry-run` flag to CLI
- [x] Modify apply_metadata_to_images() to accept dry_run parameter
- [x] Modify apply_metadata_to_videos() to accept dry_run parameter
- [x] Skip actual file writing in dry-run mode
- [x] Print detailed report showing what would be changed
- [x] Show before/after values for each metadata field (DateTimeOriginal, GPS, Description, creation_time, location, comment)
- [x] Test dry-run mode with images and videos

**Dry-Run Output Example:**
```
[DRY RUN] Would update: Unbenannt1.gif
          DateTimeOriginal: None -> 1998:02:03 11:32:40

[DRY RUN] Would update: VID-20241224-WA0019.mp4
          creation_time: None -> 2024-12-24T08:17:32 UTC
```

**Runnable:** 
- `python organizer.py <source> <destination> --apply-metadata` (applies changes)
- `python organizer.py <source> <destination> --apply-metadata --dry-run` (preview only)

---

## Slice 7: Progress Bars ✅
**Goal:** Add visual progress indicators for long-running operations

- ✅ Install tqdm library for progress bars
- ✅ Add progress bar for ZIP extraction
- ✅ Add progress bar for metadata scanning
- ✅ Add progress bar for image metadata application
- ✅ Add progress bar for video metadata application
- ✅ Test with large datasets to ensure smooth updates
- ✅ Update TODO.md

**Runnable:** 
- `python organizer.py <source> <destination> --apply-metadata` (shows progress bars)

---

## Future Enhancements

### Already Implemented ✅
- ✅ Handle geolocation metadata (GPS coordinates for images and videos)
- ✅ Support additional metadata fields (description/caption)
- ✅ Dry-run mode for previewing changes
- ✅ Multi-threaded extraction with configurable workers

### Not Yet Implemented
- [ ] Internationalization support (i18n with gettext)
- [ ] Add configuration file support
- [ ] Add logging to file
- [ ] Support for additional video formats (AVI, MKV, etc.)
- [ ] Batch processing with resume capability
