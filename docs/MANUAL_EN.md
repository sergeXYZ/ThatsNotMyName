# That's Not My Name — Quick Manual

## What it does

Writes names and colours from a spreadsheet into a **copy** of a d&b R1 project (`.dbpr`) and/or Create.Control (`.dbcc`). Originals stay unchanged.

## Spreadsheet

Template: [`templates/TNMN-Input-Liste-Template.xlsx`](../templates/TNMN-Input-Liste-Template.xlsx)

| Column | Meaning |
|--------|---------|
| **Input Number** | Matrix input (required) |
| **Input Name** | Display name; blank → padded number only |
| **Group** | Optional group name for remote/positioning views |
| **Position x / y** | Optional metre positions for sound objects |
| **d&b R1 colours** | Colour swatches only (23 R1 colours); fills on Input Name/Number set object colour |

Formats: `.xlsx`, `.xlsm`, `.csv`, `.numbers`.

## R1 (`.dbpr`)

1. Choose spreadsheet and R1 file; set destination folder and filename.
2. Options as needed:
   - **Name matrix inputs** — write matrix channel names
   - **Name existing objects on all positioning views** — rename existing positioning objects
   - **Change object colors** — cell fills → nearest R1 colour
   - **Build groups, remote & positioning views** — group tree + views from the Group column
   - **Build Soundscape Output Master EQ** — tick Function Groups under *Soundscape Outputs*; creates `Soudscape Output Master EQ` plus a remote view with matrix-output EQ
3. **Apply** — writes a copy only.

If the file has no DS100/DS100M/DS110, the app asks which processor to add to the copy.

## Create.Control (`.dbcc`)

Replaces every sound object from the spreadsheet. Optional colours and switch to 128×64 Extra-large (XL) I/O.

## macOS note

Unsigned download: first open via **System Settings → Privacy & Security → Open Anyway**.

## Windows note

SmartScreen: **Run anyway**. Setup installs WebView2 when needed.
