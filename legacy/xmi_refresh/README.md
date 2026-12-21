# xmi_refresh

Converts EXPRESS and PSD XML into multi-file Papyrus UML. Written by Thomas Krijnen, with
contributions by Geert Hesselink, in [AECgeeks/xmi-refresh-code](https://github.com/AECgeeks/xmi-refresh-code),
where it built the IFC4.4 UML. Imported here with its history (main at 8d75a48, plus the
IfcDoc folder input of AECgeeks/xmi-refresh-code#3) to rebuild the UML of releases that exist
only as EXPRESS, PSD and IfcDoc: IFC2x3 TC1 and IFC4 ADD2 TC1, later IFC4.1 and 4.2.

| File | What |
|---|---|
| `express_to_xmi.py` | command line: EXPRESS to UML; `--psd` adds property and quantity sets, `--ifcdoc-dir` takes packages and deprecation from an IfcDoc folder export, `--ea` from an Enterprise Architect XMI |
| `xmi.py` | the UML model and its XMI serialisation |
| `xmi_parse.py` | reads an Enterprise Architect XMI (`--ea`) |
| `psd.py` | reads PSD XML |
| `tests/` | `python -m pytest legacy/xmi_refresh/tests` |

Needs `openpyxl` and `toposort` on top of `requirements.txt`.
