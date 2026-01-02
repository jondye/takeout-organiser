# Google Takeout Photo Organizer

## Project Description

A Python command-line utility to process photos and videos downloaded from Google Photos via Google Takeout.

## Background

Google Takeout exports contain:
- **Multiple ZIP files** named `takeout-*.zip`
- **Image files** in various formats (JPG, PNG, GIF, etc.)
- **Video files** in various formats (MP4, MOV, AVI, MKV, etc.)
- **Metadata files** with `.supplemental-metadata.json` extension containing:
  - Photo taken time and creation time
  - Geolocation data (latitude, longitude, altitude)
  - Title and description
  - Image views count
  - Google Photos origin information

## Problem Statement

The ZIP archives contain duplicate folder structures across different files that need to be merged. Some media files have associated metadata in separate JSON files that needs to be applied to the original media files when that metadata is missing from the files themselves.

## Solution

Create a command-line utility that:

1. **Extracts files** from one or more ZIP archives
2. **Merges folders** with the same name across different ZIP files
3. **Applies metadata** from `.supplemental-metadata.json` files to their corresponding media files
4. **Handles missing metadata** by only updating files where metadata is absent
5. **Supports dry-run mode** to preview changes without applying them

## Requirements

### Core Functionality
- Accept a folder or list of files as parameters
- Extract all files to a destination folder
- Merge folders with identical names from different ZIP files
- Apply metadata to image and video files where missing

### CLI Features
- Dry-run option to describe changes without applying them
- Progress tracking and logging
- Error handling and validation

### Internationalization
- All human-readable strings must be internationalizable
- Initial translations required for:
  - English (en_gb)
  - German (de_de)

## Implementation

Language: Python

## File Structure Analysis

Based on examination of sample ZIP files:

```
takeout-*.zip
└── Takeout/
    └── Google Fotos/
        ├── Fotos von 1998/
        ├── Fotos von 1999/
        ├── Fotos von 2002/
        ├── Fotos von 2003/
        ├── Fotos von 2004/
        └── ...
```

### Metadata JSON Format

```json
{
  "title": "filename.jpg",
  "description": "",
  "imageViews": "20",
  "creationTime": {
    "timestamp": "1598663739",
    "formatted": "29.08.2020, 01:15:39 UTC"
  },
  "photoTakenTime": {
    "timestamp": "886505560",
    "formatted": "03.02.1998, 11:32:40 UTC"
  },
  "geoData": {
    "latitude": 0.0,
    "longitude": 0.0,
    "altitude": 0.0,
    "latitudeSpan": 0.0,
    "longitudeSpan": 0.0
  },
  "url": "https://photos.google.com/photo/...",
  "googlePhotosOrigin": {
    "driveDesktopUploader": {
      "version": "BACKUP_AND_SYNC"
    }
  }
}
```
