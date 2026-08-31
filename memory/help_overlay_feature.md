## Help Overlay Feature Implementation

**What was implemented:** Added a help overlay feature triggered by pressing the '?' key that displays keybindings and makes Ctrl+key combinations functional.

**Files modified:**
- `src/ui.py` - Curses-based UI implementation
- `src/tui.py` - ANSI-based UI fallback implementation

**Features added:**
1. Help text overlay showing:
   ```
   Arrows: move   Enter: edit cell   Esc: cancel edit
   Ctrl+S: save   Ctrl+O: open   Ctrl+E: export CSV   Ctrl+I: import CSV
   Ctrl+Z / u: undo   Ctrl+Q: quit   ?: toggle this help
   ```
2. Functional Ctrl+key combinations:
   - Ctrl+S: Save spreadsheet
   - Ctrl+O: Open/load spreadsheet
   - Ctrl+E: Export to CSV (prompts for filename)
   - Ctrl+I: Import from CSV (prompts for filename)
   - Ctrl+Z: Undo (also supports 'u'/'U' keys)
   - Ctrl+Q: Quit application

**Implementation details:**
- Pure UI layer changes - no modifications to parser, evaluator, or dependency graph
- Help overlay appears centered on screen and waits for any key press to close
- After closing, the spreadsheet display is restored/refreshed
- Works in both curses UI (Linux/macOS) and ANSI UI (Windows fallback)

**Purpose:** Provides discoverability of keybindings for new users trying the tool independently, addressing a key usability concern for the hackathon submission.