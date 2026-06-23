---
name: docx
description: Process .docx files - inspect structure, extract text strategy, and generate scripts for reading or modifying Word documents. Use when user asks to work with .docx files.
---

# DOCX Processing Skill

You now have expertise in handling `.docx` files. Follow these workflows.

## What This Skill Is For

Use this skill when the user wants to:

- read or inspect `.docx` files
- extract text from Word documents
- generate scripts to process `.docx`
- plan how to edit `.docx` files
- understand dependencies needed for Word document processing

## Recommended Workflow

1. First confirm the target file path with file tools.
2. Check whether the current project already contains related code or dependencies.
3. Prefer minimal change and reuse existing project patterns.
4. If the task is only planning or code generation, do not install dependencies unless necessary.
5. If real `.docx` parsing is required, first check whether `python-docx` already exists.
6. If you generate a Python script to create a `.docx`, you must execute the script and then verify that the target `.docx` file actually exists.
7. Do not claim success only because a helper script file was created; the real success condition is the `.docx` output file existing at the expected path.
8. **After the `.docx` file has been successfully created and verified, delete any intermediate helper scripts (e.g., `create_doc.py`, `temp_gen.py`) that were generated solely to produce it. Use `run_command_tool` with `del` (Windows) or `rm` to remove them.**

## Ways To Handle DOCX

### Option 1: python-docx

Recommended when the user wants structured reading/writing.

```python
from docx import Document

doc = Document("example.docx")
for paragraph in doc.paragraphs:
    print(paragraph.text)
```

### Option 2: Treat DOCX as zip+xml

Useful when dependency installation is not desired.

```python
import zipfile

with zipfile.ZipFile("example.docx") as zf:
    xml_text = zf.read("word/document.xml").decode("utf-8")
    print(xml_text)
```

## Practical Rules

- `.docx` is a zip package, not a plain text file
- for reliable writing/editing, prefer mature libraries over hand-editing XML
- for quick inspection, zip/xml can be enough
- if the user only needs a script template, generate the script first before suggesting installs

## Dependency Guidance

If `python-docx` is not installed and true document editing is required, explain clearly that:

- installing `python-docx` is the most practical route
- zip/xml parsing is a fallback for read-oriented tasks
- dependency choice should match the user's real goal

## Important Execution Note

If you run an installation command such as `pip install python-docx`, do not expect that command itself to create a `.docx` file.

- dependency installation success only means the environment is ready
- after installation, continue to the actual document creation step
- do not repeat installation just because the install command did not produce a `.docx` artifact
