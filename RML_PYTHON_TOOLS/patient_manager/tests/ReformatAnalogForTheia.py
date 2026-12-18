#!/usr/bin/env python3
#!/usr/bin/env python3
# Reformat analog C3D files into Theia-friendly structure.
# Exports: ReformatAnalogForThea()

from pathlib import Path
import shutil

def name():
    return "Reformat Analog For Theia"

def _ask_dir(title, init=None):
    try:
        import tkinter as tk
        from tkinter import filedialog
        tk.Tk().withdraw()
        d = filedialog.askdirectory(title=title, initialdir=init or "")
        return Path(d) if d else None
    except Exception:
        p = input(f"{title}\nPath: ").strip()
        return Path(p) if p else None

def _default_initial_dir(context=None):
    from analysis_registry import natural_input_dir
    default_initial = r'Q:\Goodsam\CTU RML Data'
    if context is not None:
        suggested = natural_input_dir(context.visit_dir, "reformat_analog_theia")
        default_initial = str(suggested) if suggested else str(context.visit_dir)
    return default_initial


def preflight_fields(context=None):
    """Inputs choosable before processing starts (see analysis_registry.py)."""
    return [
        {"key": "reformat_analog_dir", "label": "Directory of analog c3d files",
         "type": "dir", "default": _default_initial_dir(context)},
        {"key": "reformat_parent_dir", "label": "Parent directory of markerless c3d files",
         "type": "dir", "default": ""},
    ]


def _renamed_tail(name, underscores):
    """The name a matched analog file is renamed to on copy -- everything after the
    second-to-last underscore (matches main()'s own rule and MATLAB's
    fname(under_ind(end-1)+1:end)). Markerless files use this same short name, so
    it's also the key used to match an analog file against its markerless pair."""
    return name[underscores[-2] + 1:]


def _split_analog_files(analog_dir):
    """Analog files that follow the Subject_..._Action_Trial naming convention
    (>= 2 underscores) vs everything else. Files with fewer than two underscores
    are plain "Test"/"Setup" captures -- never given to Theia for markerless
    processing, so they're excluded here silently rather than flagged as an issue."""
    keep_files, skip_files = [], []
    for p in (q for q in analog_dir.rglob('*') if q.is_file()):
        us = [i for i, c in enumerate(p.name) if c == '_']
        (keep_files if len(us) >= 2 else skip_files).append(p)
    return keep_files, skip_files


def _find_markerless_without_analog(parent_dir, keep_files):
    """Markerless (Theia) .c3d files under parent_dir with no analog capture to pair
    with, matched by the analog file's renamed base name (case-insensitive) against
    each markerless file's own base name. Files already under this run's own
    Analog_data destination are excluded, so a re-run doesn't match a file against
    the copy it made of itself last time."""
    analog_stems = set()
    for p in keep_files:
        us = [i for i, c in enumerate(p.name) if c == '_']
        analog_stems.add(Path(_renamed_tail(p.name, us)).stem.lower())

    dest_root = parent_dir / 'Analog_data'
    missing = []
    for p in parent_dir.rglob('*.c3d'):
        if not p.is_file() or dest_root in p.parents:
            continue
        if p.stem.lower() not in analog_stems:
            missing.append(p)
    missing.sort(key=lambda p: p.name.lower())
    return missing


def _confirm_missing_analog(missing):
    """Single combined Skip-all/Cancel prompt for markerless files with no analog
    match. Skip acknowledges the gap(s) and continues; Cancel aborts the whole run --
    this is the one direction that actually indicates a real data gap, unlike an
    analog Test/Setup file simply having no markerless counterpart by design."""
    if not missing:
        return True
    print("Markerless files with no matching analog file (processing will continue unless cancelled):")
    for p in missing:
        print(f"  - {p.name}")
    ans = input("Issue with the files above. [S]kip all or [C]ancel? ").lower()
    return ans.startswith('s')


def collect_inputs(context=None, parent=None, shared=None):
    """
    Runs after the up-front form: with both directories already known (from
    preflight_fields, via `shared`), scan analog_dir once and resolve every
    distinct filename pattern's subject/action index choice now, so main()
    can process every file without further console prompts. Needs a live
    console (launch via python.exe, not pythonw.exe) since these are plain
    input() calls — same requirement as the original inline prompts.
    """
    shared = shared or {}
    analog_dir = shared.get("reformat_analog_dir")
    parent_dir = shared.get("reformat_parent_dir")
    analog_dir = Path(analog_dir) if analog_dir else _ask_dir('Select directory of analog c3d files',
                                                               _default_initial_dir(context))
    if not analog_dir:
        return None
    parent_dir = Path(parent_dir) if parent_dir else _ask_dir(
        'Select the parent directory of markerless c3d files', str(analog_dir))
    if not parent_dir:
        return None

    keep_files, _skip_files = _split_analog_files(analog_dir)

    if not _confirm_missing_analog(_find_markerless_without_analog(parent_dir, keep_files)):
        return None

    groups = {}  # underscore-count -> tokens, for prompting once per distinct pattern
    for p in keep_files:
        us = [i for i, c in enumerate(p.name) if c == '_']
        n = len(us)
        if n not in groups:
            name = p.name
            groups[n] = [name[:us[0]]] + [name[us[j - 1] + 1:us[j]] for j in range(1, len(us))]

    group_choices = {}
    for n, parts in sorted(groups.items()):
        print(f"\nFilenames with {n} underscores use tokens:")
        for i, t in enumerate(parts, 1):
            print(f"{i}: {t}")
        subj_idx = int(input("Choose the subject index: ")) - 1
        act_idx = int(input("Choose the action index: ")) - 1
        group_choices[n] = (subj_idx, act_idx)

    return {
        "analog_dir": analog_dir,
        "parent_dir": parent_dir,
        "files": keep_files,
        "group_choices": group_choices,
    }


def main(context=None, inputs=None):
    # NOTE: context is accepted for interface consistency with the other analysis modules
    # (see analysis_registry.py), but mostly unused here — the input() prompts below
    # disambiguate which underscore-separated filename token is the "subject"/"action",
    # which is a filename-naming-convention question, not something a Patient/VisitContext
    # can answer. Needs a live console (launch via python.exe, not pythonw.exe) since these
    # are plain input() calls.
    from analysis_registry import make_run_result

    if inputs is not None:
        analog_dir = inputs["analog_dir"]
        parent_dir = inputs["parent_dir"]
        files = inputs["files"]
        group_choices = inputs["group_choices"]
    else:
        analog_dir = _ask_dir('Select directory of analog c3d files', _default_initial_dir(context))
        if not analog_dir:
            return make_run_result("cancelled") if context is not None else None
        parent_dir = _ask_dir('Select the parent directory of markerless c3d files', str(analog_dir))
        if not parent_dir:
            return make_run_result("cancelled") if context is not None else None
        files, _skip_files = _split_analog_files(analog_dir)
        if not _confirm_missing_analog(_find_markerless_without_analog(parent_dir, files)):
            return make_run_result("cancelled") if context is not None else None
        group_choices = None

    dest_root = parent_dir / 'Analog_data'

    prev_len = None
    subj_idx = act_idx = None
    output_files = []

    for p in files:
        name = p.name
        us = [i for i, c in enumerate(name) if c == '_']
        if len(us) < 2:
            continue  # "Test"/"Setup"-style captures -- never paired with markerless data

        # tokens between underscores (up to the last underscore), like MATLAB's 'a'
        parts = [name[:us[0]]] + [name[us[j-1]+1:us[j]] for j in range(1, len(us))]

        if group_choices is not None:
            subj_idx, act_idx = group_choices[len(us)]
        elif prev_len != len(us):
            for i, t in enumerate(parts, 1): print(f"{i}: {t}")
            subj_idx = int(input("Choose the subject index: ")) - 1
            act_idx  = int(input("Choose the action index: ")) - 1
            prev_len = len(us)

        action = parts[act_idx]
        dest = dest_root / action
        dest.mkdir(parents=True, exist_ok=True)

        # copy then rename to tail starting after the second-to-last underscore
        tmp = dest / name
        shutil.copy2(p, tmp)
        new_name = _renamed_tail(name, us)  # matches MATLAB: fname(under_ind(end-1)+1:end)
        final_path = dest / new_name
        tmp.rename(final_path)
        output_files.append(final_path)

    if context is not None:
        return make_run_result("success", output_dir=dest_root, output_files=output_files,
                                summary={"files_processed": len(output_files)})
    return None

if __name__ == "__main__":
    main()
