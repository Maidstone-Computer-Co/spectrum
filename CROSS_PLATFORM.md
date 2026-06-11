# Cross-Platform Compatibility Guide

This document describes the cross-platform fixes implemented for SQLite and state file handling across macOS, Linux, and Windows.

## Summary of Changes

### 1. Session State File Location (`spectrum/utils/session.py`)

**Issue**: Session state file was hardcoded to `~/.spectrum/session.json`, which is not idiomatic for Windows.

**Solution**: 
- Detect platform using `platform.system()`
- Use platform-appropriate config directory:
  - **macOS/Linux**: `~/.spectrum/session.json`
  - **Windows**: `%APPDATA%\.spectrum\session.json` (typically `C:\Users\<username>\AppData\Roaming\.spectrum\session.json`)

**Implementation**:
- Added `_get_config_dir()` classmethod to detect platform and return appropriate path
- Added `_get_config_file()` classmethod to get full path to `session.json`
- Updated `load()`, `save()`, and all methods to use `_get_config_file()`

### 2. SQLite Database Configuration (`spectrum/db/schema.py` and `spectrum/db/project_db.py`)

**Issues**:
- SQLite journal mode not configured (defaults to delete mode, less safe)
- No explicit foreign key enforcement across platforms
- Path normalization inconsistent

**Solutions**:

#### SQLite PRAGMAs
Added three critical pragmas for reliability and cross-platform safety:

```python
conn.execute("PRAGMA journal_mode=WAL")      # Write-Ahead Logging
conn.execute("PRAGMA synchronous=NORMAL")    # Balance safety/performance
conn.execute("PRAGMA foreign_keys=ON")       # Enforce referential integrity
```

**Benefits**:
- **WAL mode**: Better concurrent access, safer crash recovery on all platforms
- **Synchronous NORMAL**: Reduced disk I/O while maintaining data safety
- **Foreign keys**: Prevents orphaned records, enforces schema constraints

#### Path Normalization
- Updated `ProjectDB.open()` to use `Path.resolve()` for absolute path conversion
- Ensures consistent path storage regardless of how users pass paths (relative/absolute)
- Prevents SQLite from creating multiple database instances for same file

#### Configuration Method
Added `_configure_connection()` static method to `ProjectDB` to apply pragmas:
- Called when creating new database
- Called when opening existing database
- Ensures consistent configuration across app lifetime

### 3. Tests

Added comprehensive cross-platform tests:

**`tests/test_session.py`**:
- `TestSessionCrossPlatform` class with platform detection tests
- Tests for Darwin (macOS), Linux, and Windows platform detection
- Verifies correct config directory selection per platform

**`tests/test_project_db.py`**:
- `test_wal_mode_enabled()`: Verifies WAL mode is active
- `test_foreign_keys_enabled()`: Verifies foreign keys are enforced
- `test_path_normalization_on_open()`: Verifies paths are resolved to absolute

## Files Modified

1. **spectrum/utils/session.py**
   - Added platform detection
   - Implemented platform-specific config directory selection

2. **spectrum/db/schema.py**
   - Added SQLite PRAGMA configuration in `init_schema()`

3. **spectrum/db/project_db.py**
   - Added `_configure_connection()` method
   - Updated `create()` to call `_configure_connection()`
   - Updated `open()` to call `_configure_connection()` and use `Path.resolve()`

4. **tests/test_session.py**
   - Updated fixture to work with new `_get_config_file()` method
   - Added `TestSessionCrossPlatform` class

5. **tests/test_project_db.py**
   - Added SQLite configuration verification tests
   - Added path normalization test

## Verification

To verify cross-platform compatibility:

1. **Session state file creation**:
   ```bash
   # After running the app, check for session file in correct location
   # macOS/Linux: ~/.spectrum/session.json
   # Windows: %APPDATA%\.spectrum\session.json
   ```

2. **SQLite WAL mode**:
   ```bash
   # Check .spectrum database in project folder
   # Should have accompanying .spectrum-wal and .spectrum-shm files
   sqlite3 .spectrum "PRAGMA journal_mode"  # Should return "wal"
   ```

3. **Run tests**:
   ```bash
   pytest tests/test_session.py -v
   pytest tests/test_project_db.py -v
   ```

## Platform-Specific Notes

### macOS
- File system is case-insensitive by default but preserves case
- Supports symlinks and hard links
- Home directory can have special characters

### Linux
- File system is case-sensitive
- Full support for POSIX paths
- Various desktop standards for config directories (but `~/.spectrum/` is portable)

### Windows
- File system is case-insensitive
- Uses backslash as path separator (handled by `pathlib`)
- `%APPDATA%` is the standard location for application data
- May have special characters in paths (Unicode-aware via `pathlib`)

## Best Practices

1. **Always use `pathlib.Path`** for path operations - it handles OS-specific separators
2. **Always call `.resolve()`** when storing paths to normalize them
3. **Use `str(Path(...))` when passing to external libraries** (like sqlite3.connect)
4. **Never hardcode path separators** - let pathlib handle it
5. **Test on all three platforms** before deployment

## Potential Future Improvements

1. Consider using `appdirs` library for more sophisticated platform directory selection
2. Add logging for session/database operations to aid debugging
3. Implement database integrity checks on startup
4. Add migration utilities for data across different SQLite configurations
