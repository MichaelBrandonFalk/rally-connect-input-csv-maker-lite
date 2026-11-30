from __future__ import annotations

import json
import queue
import threading
import tkinter as tk
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from . import __version__
from .avails import apply_avails_dates, clear_avails_dates, validate_avails_parent_sku_conflicts
from .mapper import (
    apply_genre_main_normalization,
    apply_language_defaults,
    apply_premiere_year_fallback,
    apply_rating_defaults,
    extract_template_fields,
    load_mapping_rules,
    map_records,
    validate_max_lengths,
    validate_genre_main_values,
    validate_metadata_presence_fields,
    validate_required_fields,
    validate_sku_identifier_fields,
)
from .mapping_catalog import build_mapping_catalog, export_mapping_catalog
from .metadata_smart_sheet import apply_metadata_smart_sheet, load_metadata_smart_sheet_store
from .output_paths import build_output_paths
from .parent_rows import ensure_episode_parent_rows, normalize_parent_rows
from .publish import (
    ALL_ENDPOINT_HEADERS,
    ENDPOINT_OPTIONS,
    PUBLISH_TYPES,
    TRUTH_ENDPOINT_HEADER,
    apply_publish_endpoints,
)
from .readers import read_source_headers, read_sources
from .schema import bundled_icon_path, bundled_template_path
from .validator import validate_output_csv
from .workbook import write_csv, write_warning_report, write_workbook

DEFAULT_SELECTED_ENDPOINT_HEADERS = frozenset(set(ALL_ENDPOINT_HEADERS) - {TRUTH_ENDPOINT_HEADER})
DEFAULT_SELECT_ALL_ENDPOINTS = DEFAULT_SELECTED_ENDPOINT_HEADERS == frozenset(ALL_ENDPOINT_HEADERS)
DEFAULT_SELECT_ALL_EXCEPT_TRUTH = DEFAULT_SELECTED_ENDPOINT_HEADERS == frozenset(
    set(ALL_ENDPOINT_HEADERS) - {TRUTH_ENDPOINT_HEADER}
)


@dataclass(frozen=True)
class RunRequest:
    whatson_source: Path
    avails_source: Path | None
    metadata_smart_sheet_source: Path | None
    additional_paths: list[Path]
    output_folder: Path
    template_path: Path
    mapping_path: Path | None
    publish_type: str
    selected_endpoints: set[str]


@dataclass(frozen=True)
class ValidatorRequest:
    csv_path: Path
    output_folder: Path
    template_path: Path
    mapping_path: Path | None


class SettingsDialog(tk.Toplevel):
    def __init__(self, app: RallyConnectApp) -> None:
        super().__init__(app)
        self.app = app
        self.title("Settings")
        self.geometry("840x240")
        self.minsize(760, 240)
        self.transient(app)
        self.focus_set()
        self._build()

    def _build(self) -> None:
        root = ttk.Frame(self, padding=16)
        root.pack(fill=tk.BOTH, expand=True)
        root.columnconfigure(1, weight=1)

        self._path_row(root, 0, "Template", self.app.template_var, self._pick_template)
        self._path_row(root, 1, "Mapping JSON", self.app.mapping_var, self._pick_mapping)
        self._path_row(root, 2, "Output Folder", self.app.output_folder_var, self._pick_output_folder)


        ttk.Button(root, text="Show Mappings", command=self._show_mappings).grid(row=4, column=0, sticky="w", pady=(16, 0))
        ttk.Button(root, text="Done", command=self.destroy).grid(row=4, column=2, sticky="e", pady=(16, 0))

    def _path_row(self, parent: ttk.Frame, row: int, label: str, variable: tk.StringVar, command) -> None:
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", pady=5)
        ttk.Entry(parent, textvariable=variable).grid(row=row, column=1, sticky="ew", padx=8, pady=5)
        ttk.Button(parent, text="Browse", command=command).grid(row=row, column=2, sticky="e", pady=5)

    def _pick_template(self) -> None:
        path = filedialog.askopenfilename(filetypes=[("Excel workbooks", "*.xlsx *.xlsm"), ("All files", "*.*")])
        if path:
            self.app.template_var.set(path)

    def _pick_mapping(self) -> None:
        path = filedialog.askopenfilename(filetypes=[("JSON files", "*.json"), ("All files", "*.*")])
        if path:
            self.app.mapping_var.set(path)

    def _pick_output_folder(self) -> None:
        path = filedialog.askdirectory()
        if path:
            self.app.output_folder_var.set(path)

    def _show_mappings(self) -> None:
        MappingsDialog(self.app, self)


class MappingsDialog(tk.Toplevel):
    def __init__(self, app: RallyConnectApp, parent: tk.Toplevel) -> None:
        super().__init__(parent)
        self.app = app
        self.title("Mappings")
        self.geometry("980x560")
        self.minsize(820, 420)
        self.transient(parent)
        self._build()

    def _build(self) -> None:
        root = ttk.Frame(self, padding=16)
        root.pack(fill=tk.BOTH, expand=True)
        root.rowconfigure(0, weight=1)
        root.columnconfigure(0, weight=1)

        text_frame = ttk.Frame(root)
        text_frame.grid(row=0, column=0, columnspan=3, sticky="nsew")
        text_frame.rowconfigure(0, weight=1)
        text_frame.columnconfigure(0, weight=1)

        self.text = tk.Text(text_frame, wrap="word", font=("Helvetica", 13), padx=12, pady=12, spacing3=8)
        self.text.grid(row=0, column=0, sticky="nsew")
        scrollbar = ttk.Scrollbar(text_frame, orient=tk.VERTICAL, command=self.text.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.text.configure(yscrollcommand=scrollbar.set)
        self._populate()

        ttk.Button(root, text="Export Mappings", command=self._export_mappings).grid(row=1, column=0, sticky="w", pady=(12, 0))
        ttk.Button(root, text="Customize Mappings", command=self._customize_mappings).grid(row=1, column=1, sticky="w", pady=(12, 0), padx=(8, 0))
        ttk.Button(root, text="Close", command=self.destroy).grid(row=1, column=2, sticky="e", pady=(12, 0))

    def _populate(self) -> None:
        try:
            fields, rules, source_headers = self._mapping_context()
            rows = build_mapping_catalog(fields, rules, source_headers=source_headers)
        except Exception as exc:  # pragma: no cover - GUI error display
            self.text.insert(tk.END, f"Could not load mappings: {exc}")
            return

        if source_headers:
            self.text.insert(tk.END, f"WhatsOn fields loaded: {', '.join(source_headers)}\n\n")
        for row in rows:
            self.text.insert(
                tk.END,
                f"{row['Output Field']} | Priority {row['Priority']} | {row['Source']}\n"
                f"  {row['Behavior']}\n"
                f"  Source fields/details: {row['Details']}\n"
                f"  Transform/formula: {row['Transform / Formula']}\n\n",
            )

    def _export_mappings(self) -> None:
        timestamp = datetime.now().strftime("%Y_%m_%d_%H_%M_%S")
        path = filedialog.asksaveasfilename(
            parent=self,
            initialdir=self.app.output_folder_var.get() or str(Path.home() / "Downloads"),
            initialfile=f"rally_connect_lite_mappings_{timestamp}.xlsx",
            defaultextension=".xlsx",
            filetypes=[("Excel workbooks", "*.xlsx"), ("All files", "*.*")],
        )
        if not path:
            return
        try:
            fields, rules, source_headers = self._mapping_context()
            export_mapping_catalog(Path(path), fields, rules, source_headers=source_headers)
            self.app._log(f"Mappings exported: {path}")
            messagebox.showinfo("Mappings exported", f"Saved mappings to:\n{path}", parent=self)
        except Exception as exc:  # pragma: no cover - GUI error display
            messagebox.showerror("Export failed", str(exc), parent=self)

    def _customize_mappings(self) -> None:
        MappingEditorDialog(self.app, self)

    def _mapping_context(self):
        fields = extract_template_fields(Path(self.app.template_var.get()))
        mapping_path = Path(self.app.mapping_var.get()) if self.app.mapping_var.get().strip() else None
        return fields, load_mapping_rules(mapping_path), self._whatson_source_headers()

    def _whatson_source_headers(self) -> list[str] | None:
        source_path = self.app.whatson_source_var.get().strip()
        if not source_path:
            return None
        try:
            return read_source_headers(Path(source_path))
        except Exception as exc:
            self.app._log(f"Could not read WhatsOn headers for mapping display: {exc}")
            return None


class MappingEditorDialog(tk.Toplevel):
    def __init__(self, app: RallyConnectApp, parent: tk.Toplevel) -> None:
        super().__init__(parent)
        self.app = app
        self.title("Customize Mappings")
        self.geometry("820x560")
        self.minsize(700, 420)
        self.transient(parent)
        self._build()

    def _build(self) -> None:
        root = ttk.Frame(self, padding=16)
        root.pack(fill=tk.BOTH, expand=True)
        root.rowconfigure(0, weight=1)
        root.columnconfigure(0, weight=1)

        self.text = tk.Text(root, wrap="none")
        self.text.grid(row=0, column=0, columnspan=3, sticky="nsew")
        self.text.insert(tk.END, self._initial_mapping_text())

        ttk.Button(root, text="Save Mapping JSON", command=self._save).grid(row=1, column=0, sticky="w", pady=(12, 0))
        ttk.Button(root, text="Close", command=self.destroy).grid(row=1, column=2, sticky="e", pady=(12, 0))

    def _initial_mapping_text(self) -> str:
        mapping_path = Path(self.app.mapping_var.get()) if self.app.mapping_var.get().strip() else None
        if mapping_path and mapping_path.exists():
            return mapping_path.read_text(encoding="utf-8")
        return json.dumps(
            {
                "fields": {
                    "titleVod": ["Program Title", "Movie Name"],
                    "genreMain": ["Category"]
                },
                "defaults": {},
                "required_fields": []
            },
            indent=2,
        )

    def _save(self) -> None:
        text = self.text.get("1.0", tk.END).strip()
        try:
            json.loads(text)
        except json.JSONDecodeError as exc:
            messagebox.showerror("Invalid JSON", str(exc), parent=self)
            return

        mapping_path = Path(self.app.mapping_var.get()) if self.app.mapping_var.get().strip() else None
        if not mapping_path:
            path = filedialog.asksaveasfilename(
                parent=self,
                initialdir=self.app.output_folder_var.get() or str(Path.home() / "Downloads"),
                initialfile="rally_connect_custom_mapping.json",
                defaultextension=".json",
                filetypes=[("JSON files", "*.json"), ("All files", "*.*")],
            )
            if not path:
                return
            mapping_path = Path(path)
            self.app.mapping_var.set(str(mapping_path))

        mapping_path.write_text(text + "\n", encoding="utf-8")
        self.app._log(f"Mapping JSON saved: {mapping_path}")
        messagebox.showinfo("Mapping saved", f"Saved mapping JSON to:\n{mapping_path}", parent=self)


class RallyConnectApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self._set_window_icon()
        self.title(f"Rally Connect Input CSV Maker Lite V{_display_version()}")
        self.geometry("900x720")
        self.minsize(820, 680)

        self.whatson_source_var = tk.StringVar()
        self.avails_source_var = tk.StringVar()
        self.metadata_smart_sheet_var = tk.StringVar()
        self.validator_csv_var = tk.StringVar()
        self.additional_paths: list[Path] = []
        self.template_var = tk.StringVar(value=str(bundled_template_path()))
        self.mapping_var = tk.StringVar()
        self.output_folder_var = tk.StringVar(value=str(Path.home() / "Downloads"))
        self.publish_type_var = tk.StringVar(value=PUBLISH_TYPES[0])
        self.endpoint_vars = {
            header: tk.BooleanVar(value=header in DEFAULT_SELECTED_ENDPOINT_HEADERS)
            for _, header in ENDPOINT_OPTIONS
        }
        self.select_all_endpoints_var = tk.BooleanVar(value=DEFAULT_SELECT_ALL_ENDPOINTS)
        self.select_all_except_truth_var = tk.BooleanVar(value=DEFAULT_SELECT_ALL_EXCEPT_TRUTH)
        self._syncing_endpoint_vars = False
        self._main_thread_id = threading.get_ident()
        self._ui_queue: queue.Queue[tuple[str, tuple[str, ...]]] = queue.Queue()

        self._build()
        self.after(50, self._process_ui_queue)

    def _set_window_icon(self) -> None:
        try:
            self._icon_image = tk.PhotoImage(file=str(bundled_icon_path()))
            self.iconphoto(True, self._icon_image)
        except (OSError, tk.TclError):
            self._icon_image = None

    def _build(self) -> None:
        root = ttk.Frame(self, padding=16)
        root.pack(fill=tk.BOTH, expand=True)
        root.columnconfigure(0, weight=1)
        root.rowconfigure(1, weight=1)

        header = ttk.Frame(root)
        header.grid(row=0, column=0, sticky="ew")
        ttk.Label(header, text=f"Rally Connect Input CSV Maker Lite V{_display_version()}", font=("", 16, "bold")).pack(side=tk.LEFT)
        ttk.Button(header, text="Settings", command=self._open_settings).pack(side=tk.RIGHT)

        notebook = ttk.Notebook(root)
        notebook.grid(row=1, column=0, sticky="nsew", pady=(12, 0))

        builder_tab = ttk.Frame(notebook, padding=(0, 12, 0, 0))
        validator_tab = ttk.Frame(notebook, padding=(0, 12, 0, 0))
        notebook.add(builder_tab, text="Builder")
        notebook.add(validator_tab, text="Validator")

        self._build_builder_tab(builder_tab)
        self._build_validator_tab(validator_tab)

    def _build_builder_tab(self, root: ttk.Frame) -> None:
        root.columnconfigure(1, weight=1)
        root.rowconfigure(4, weight=1)
        root.rowconfigure(7, weight=1)

        ttk.Label(root, text="WhatsOn Source").grid(row=0, column=0, sticky="w", pady=(0, 4))
        ttk.Entry(root, textvariable=self.whatson_source_var).grid(row=0, column=1, sticky="ew", padx=8, pady=(0, 4))
        ttk.Button(root, text="Browse", command=self._pick_whatson_source).grid(row=0, column=2, sticky="e", pady=(0, 4))

        ttk.Label(root, text="Avails Source (Optional)").grid(row=1, column=0, sticky="w", pady=4)
        ttk.Entry(root, textvariable=self.avails_source_var).grid(row=1, column=1, sticky="ew", padx=8, pady=4)
        ttk.Button(root, text="Browse", command=self._pick_avails_source).grid(row=1, column=2, sticky="e", pady=4)

        ttk.Label(root, text="Metadata Smart Sheet (Optional)").grid(row=2, column=0, sticky="w", pady=4)
        ttk.Entry(root, textvariable=self.metadata_smart_sheet_var).grid(row=2, column=1, sticky="ew", padx=8, pady=4)
        ttk.Button(root, text="Browse", command=self._pick_metadata_smart_sheet).grid(row=2, column=2, sticky="e", pady=4)

        source_bar = ttk.Frame(root)
        source_bar.grid(row=3, column=0, columnspan=3, sticky="ew", pady=(8, 4))
        ttk.Label(source_bar, text="Additional Sources").pack(side=tk.LEFT)
        ttk.Button(source_bar, text="Add Sources", command=self._add_sources).pack(side=tk.RIGHT)
        ttk.Button(source_bar, text="Remove Selected", command=self._remove_selected_source).pack(side=tk.RIGHT, padx=(0, 8))

        self.source_list = tk.Listbox(root, height=7)
        self.source_list.grid(row=4, column=0, columnspan=3, sticky="nsew", pady=(0, 10))

        self._build_publish_controls(root, row=5)

        action_bar = ttk.Frame(root)
        action_bar.grid(row=6, column=0, columnspan=3, sticky="ew", pady=(0, 8))
        ttk.Button(action_bar, text="Build Files", command=self._run).pack(side=tk.RIGHT)

        self.log = tk.Text(root, height=10, wrap="word")
        self.log.grid(row=7, column=0, columnspan=3, sticky="nsew")

    def _build_validator_tab(self, root: ttk.Frame) -> None:
        root.columnconfigure(1, weight=1)
        root.rowconfigure(2, weight=1)

        ttk.Label(root, text="Input CSV").grid(row=0, column=0, sticky="w", pady=(0, 4))
        ttk.Entry(root, textvariable=self.validator_csv_var).grid(row=0, column=1, sticky="ew", padx=8, pady=(0, 4))
        ttk.Button(root, text="Browse", command=self._pick_validator_csv).grid(row=0, column=2, sticky="e", pady=(0, 4))

        action_bar = ttk.Frame(root)
        action_bar.grid(row=1, column=0, columnspan=3, sticky="ew", pady=(8, 8))
        ttk.Button(action_bar, text="Validate CSV", command=self._run_validator).pack(side=tk.RIGHT)

        self.validator_log = tk.Text(root, height=20, wrap="word")
        self.validator_log.grid(row=2, column=0, columnspan=3, sticky="nsew")

    def _build_publish_controls(self, root: ttk.Frame, row: int = 6) -> None:
        publish_frame = ttk.LabelFrame(root, text="Publish", padding=12)
        publish_frame.grid(row=row, column=0, columnspan=3, sticky="ew", pady=(0, 10))
        publish_frame.columnconfigure(1, weight=1)

        ttk.Label(publish_frame, text="What kind of publish is this").grid(row=0, column=0, sticky="w")
        ttk.Combobox(
            publish_frame,
            textvariable=self.publish_type_var,
            values=PUBLISH_TYPES,
            state="readonly",
            width=28,
        ).grid(row=0, column=1, sticky="w", padx=(12, 0))

        ttk.Label(publish_frame, text="Who is it going to?").grid(row=1, column=0, sticky="nw", pady=(12, 0))
        endpoint_frame = ttk.Frame(publish_frame)
        endpoint_frame.grid(row=1, column=1, sticky="ew", padx=(12, 0), pady=(12, 0))

        ttk.Checkbutton(
            endpoint_frame,
            text="All except Truth",
            variable=self.select_all_except_truth_var,
            command=self._toggle_all_except_truth,
        ).grid(row=0, column=0, sticky="w")
        ttk.Checkbutton(
            endpoint_frame,
            text="Select All",
            variable=self.select_all_endpoints_var,
            command=self._toggle_all_endpoints,
        ).grid(row=0, column=1, sticky="w", padx=(18, 0))

        for index, (label, header) in enumerate(ENDPOINT_OPTIONS):
            ttk.Checkbutton(
                endpoint_frame,
                text=label,
                variable=self.endpoint_vars[header],
                command=self._sync_endpoint_shortcuts,
            ).grid(
                row=1 + index // 4,
                column=index % 4,
                sticky="w",
                pady=(8, 0),
                padx=(0 if index % 4 == 0 else 18, 0),
            )

    def _pick_whatson_source(self) -> None:
        path = filedialog.askopenfilename(
            filetypes=[
                ("Supported WhatsOn sources", "*.xlsx *.xlsm *.csv"),
                ("Excel workbooks", "*.xlsx *.xlsm"),
                ("CSV", "*.csv"),
                ("All files", "*.*"),
            ]
        )
        if path:
            self.whatson_source_var.set(path)

    def _pick_avails_source(self) -> None:
        path = filedialog.askopenfilename(
            filetypes=[
                ("Supported Avails sources", "*.xlsx *.xlsm *.csv"),
                ("Excel workbooks", "*.xlsx *.xlsm"),
                ("CSV", "*.csv"),
                ("All files", "*.*"),
            ]
        )
        if path:
            self.avails_source_var.set(path)

    def _pick_metadata_smart_sheet(self) -> None:
        path = filedialog.askopenfilename(
            filetypes=[
                ("Supported Metadata Smart Sheet sources", "*.xlsx *.xlsm *.csv"),
                ("Excel workbooks", "*.xlsx *.xlsm"),
                ("CSV", "*.csv"),
                ("All files", "*.*"),
            ]
        )
        if path:
            self.metadata_smart_sheet_var.set(path)

    def _pick_validator_csv(self) -> None:
        path = filedialog.askopenfilename(
            filetypes=[
                ("CSV", "*.csv"),
                ("All files", "*.*"),
            ]
        )
        if path:
            self.validator_csv_var.set(path)

    def _add_sources(self) -> None:
        paths = filedialog.askopenfilenames(
            filetypes=[
                ("Supported sources", "*.csv *.json *.xlsx *.xlsm"),
                ("CSV", "*.csv"),
                ("JSON", "*.json"),
                ("Excel workbooks", "*.xlsx *.xlsm"),
                ("All files", "*.*"),
            ]
        )
        for path in paths:
            resolved = Path(path)
            if resolved not in self.additional_paths:
                self.additional_paths.append(resolved)
                self.source_list.insert(tk.END, str(resolved))

    def _remove_selected_source(self) -> None:
        selected = list(self.source_list.curselection())
        for index in reversed(selected):
            self.source_list.delete(index)
            del self.additional_paths[index]

    def _open_settings(self) -> None:
        SettingsDialog(self)

    def _toggle_all_except_truth(self) -> None:
        if self._syncing_endpoint_vars:
            return
        selected = (
            set(ALL_ENDPOINT_HEADERS) - {TRUTH_ENDPOINT_HEADER}
            if self.select_all_except_truth_var.get()
            else set()
        )
        self._set_endpoint_selection(selected)

    def _toggle_all_endpoints(self) -> None:
        if self._syncing_endpoint_vars:
            return
        selected = set(ALL_ENDPOINT_HEADERS) if self.select_all_endpoints_var.get() else set()
        self._set_endpoint_selection(selected)

    def _set_endpoint_selection(self, selected: set[str]) -> None:
        self._syncing_endpoint_vars = True
        try:
            for header, variable in self.endpoint_vars.items():
                variable.set(header in selected)
            self.select_all_endpoints_var.set(selected == set(ALL_ENDPOINT_HEADERS))
            self.select_all_except_truth_var.set(selected == (set(ALL_ENDPOINT_HEADERS) - {TRUTH_ENDPOINT_HEADER}))
        finally:
            self._syncing_endpoint_vars = False

    def _sync_endpoint_shortcuts(self) -> None:
        if self._syncing_endpoint_vars:
            return
        selected = self._selected_endpoints()
        self._syncing_endpoint_vars = True
        try:
            self.select_all_endpoints_var.set(selected == set(ALL_ENDPOINT_HEADERS))
            self.select_all_except_truth_var.set(selected == (set(ALL_ENDPOINT_HEADERS) - {TRUTH_ENDPOINT_HEADER}))
        finally:
            self._syncing_endpoint_vars = False

    def _selected_endpoints(self) -> set[str]:
        return {header for header, variable in self.endpoint_vars.items() if variable.get()}

    def _run(self) -> None:
        if not self.whatson_source_var.get().strip():
            messagebox.showerror("Missing WhatsOn source", "Choose a WhatsOn source file first.")
            return
        request = self._build_run_request()
        thread = threading.Thread(target=self._run_worker, args=(request,), daemon=True)
        thread.start()

    def _run_validator(self) -> None:
        if not self.validator_csv_var.get().strip():
            messagebox.showerror("Missing input CSV", "Choose an input CSV to validate first.")
            return
        request = ValidatorRequest(
            csv_path=Path(self.validator_csv_var.get()),
            output_folder=Path(self.output_folder_var.get()),
            template_path=Path(self.template_var.get()),
            mapping_path=Path(self.mapping_var.get()) if self.mapping_var.get().strip() else None,
        )
        thread = threading.Thread(target=self._run_validator_worker, args=(request,), daemon=True)
        thread.start()

    def _build_run_request(self) -> RunRequest:
        return RunRequest(
            whatson_source=Path(self.whatson_source_var.get()),
            avails_source=Path(self.avails_source_var.get()) if self.avails_source_var.get().strip() else None,
            metadata_smart_sheet_source=(
                Path(self.metadata_smart_sheet_var.get()) if self.metadata_smart_sheet_var.get().strip() else None
            ),
            additional_paths=list(self.additional_paths),
            output_folder=Path(self.output_folder_var.get()),
            template_path=Path(self.template_var.get()),
            mapping_path=Path(self.mapping_var.get()) if self.mapping_var.get().strip() else None,
            publish_type=self.publish_type_var.get(),
            selected_endpoints=self._selected_endpoints(),
        )

    def _run_worker(self, request: RunRequest) -> None:
        try:
            input_paths = [request.whatson_source] + request.additional_paths
            output_paths = build_output_paths(request.whatson_source, request.output_folder)

            self._log("Reading WhatsOn and optional source files...")
            records = read_sources(input_paths)
            fields = extract_template_fields(request.template_path)
            rules = load_mapping_rules(request.mapping_path)

            rows, _ = map_records(records, fields, rules, validate=False)
            rows, parent_warnings = ensure_episode_parent_rows(rows, fields, rules)

            clear_avails_dates(rows, fields)
            avails_matches = apply_avails_dates(rows, fields, [request.avails_source] if request.avails_source else None)
            smart_sheet_store = load_metadata_smart_sheet_store(
                [request.metadata_smart_sheet_source] if request.metadata_smart_sheet_source else None
            )
            smart_sheet_matches = apply_metadata_smart_sheet(rows, fields, smart_sheet_store)
            normalize_parent_rows(rows, fields)
            genre_normalizations = apply_genre_main_normalization(rows, fields)
            premiere_fallbacks = apply_premiere_year_fallback(rows, fields)
            language_defaults = apply_language_defaults(rows, fields)
            rating_defaults = apply_rating_defaults(rows, fields)
            publish_cells = apply_publish_endpoints(rows, fields, request.publish_type, request.selected_endpoints)
            warnings = (
                parent_warnings
                + validate_required_fields(rows, fields, rules)
                + validate_sku_identifier_fields(rows, fields)
                + validate_avails_parent_sku_conflicts(rows)
                + validate_genre_main_values(rows, fields)
                + validate_metadata_presence_fields(rows, fields)
                + validate_max_lengths(rows, fields)
            )

            self._log("Writing workbook and CSV...")
            write_workbook(request.template_path, output_paths.workbook, rows, fields)
            write_csv(output_paths.csv, rows, fields)
            write_warning_report(output_paths.warnings, warnings)

            self._log(f"Workbook: {output_paths.workbook}")
            self._log(f"CSV: {output_paths.csv}")
            self._log(f"Warnings: {output_paths.warnings}")
            self._log(
                f"Done. Records: {len(records)}. Output rows: {len(rows)}. "
                f"Avails date matches: {len(avails_matches)}. "
                f"Metadata Smart Sheet matches: {len(smart_sheet_matches)}. "
                f"Genre normalizations: {genre_normalizations}. "
                f"Premiere fallbacks: {premiere_fallbacks}. "
                f"Language defaults: {language_defaults}. "
                f"Rating defaults: {rating_defaults}. "
                f"Endpoint publish cells: {publish_cells}. "
                f"Warnings: {len(warnings)}."
            )
        except Exception as exc:  # pragma: no cover - GUI error display
            self._log(f"Error: {exc}")
            self._show_error("Build failed", str(exc))

    def _run_validator_worker(self, request: ValidatorRequest) -> None:
        try:
            output_paths = build_output_paths(request.csv_path, request.output_folder)
            fields = extract_template_fields(request.template_path)
            rules = load_mapping_rules(request.mapping_path)

            self._log_validator("Validating CSV against the Rally Connect output schema...")
            result = validate_output_csv(request.csv_path, fields, rules)
            write_warning_report(output_paths.warnings, result.warnings)

            self._log_validator(f"Input CSV: {request.csv_path}")
            self._log_validator(f"Warning report: {output_paths.warnings}")
            self._log_validator(
                f"Done. Rows checked: {result.row_count}. Columns found: {result.column_count}. "
                f"Schema warnings: {result.schema_warning_count}. "
                f"Output warnings: {result.content_warning_count}. "
                f"Total warnings: {len(result.warnings)}."
            )
        except Exception as exc:  # pragma: no cover - GUI error display
            self._log_validator(f"Error: {exc}")
            self._show_error("Validation failed", str(exc))

    def _log(self, message: str) -> None:
        if threading.get_ident() != self._main_thread_id:
            self._ui_queue.put(("log", (message,)))
            return
        self._append_log(message)

    def _log_validator(self, message: str) -> None:
        if threading.get_ident() != self._main_thread_id:
            self._ui_queue.put(("validator_log", (message,)))
            return
        self._append_validator_log(message)

    def _append_log(self, message: str) -> None:
        self.log.insert(tk.END, f"{message}\n")
        self.log.see(tk.END)

    def _append_validator_log(self, message: str) -> None:
        self.validator_log.insert(tk.END, f"{message}\n")
        self.validator_log.see(tk.END)

    def _show_error(self, title: str, message: str) -> None:
        if threading.get_ident() != self._main_thread_id:
            self._ui_queue.put(("error", (title, message)))
            return
        messagebox.showerror(title, message)

    def _process_ui_queue(self) -> None:
        while True:
            try:
                action, payload = self._ui_queue.get_nowait()
            except queue.Empty:
                break
            if action == "log":
                self._append_log(payload[0])
            elif action == "validator_log":
                self._append_validator_log(payload[0])
            elif action == "error":
                messagebox.showerror(payload[0], payload[1])
        self.after(50, self._process_ui_queue)


def main() -> None:
    app = RallyConnectApp()
    app.mainloop()


def _display_version() -> str:
    parts = __version__.split(".")
    return ".".join(parts[:2])


if __name__ == "__main__":
    main()
