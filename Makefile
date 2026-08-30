.PHONY: all run test build clean

all: build

# Build the distributable .pyz file
build:
	python build.py

# Run the application
run: build
	python outputs/spreadsheet.pyz

# Run tests
test:
	python -m unittest discover -s tests -v

# Clean build artifacts
clean:
	rm -rf outputs/__pycache__ outputs/spreadsheet.pyz
	find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete

# Rebuild and run
rebuild: clean build run