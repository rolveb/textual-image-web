"""Interactive IPython shell with inline image rendering.

Launches IPython with textual-image-web's display backend activated,
so plt.show() and PIL images render inline in the terminal.

Usage::

    python -m textual_image_web.shell
    python -m textual_image_web.shell --list-packages
    python -m textual_image_web.shell --pyodide-packages

@version 0.2.0
@verified 2026-03-31
@author Rolv Erlend Bredesen
"""
from __future__ import annotations

import importlib
import sys
from pathlib import Path


# Packages commonly available in Pyodide (2024.x)
# https://pyodide.org/en/stable/usage/packages-in-pyodide.html
PYODIDE_PACKAGES = sorted([
    "numpy", "scipy", "pandas", "matplotlib", "scikit-learn", "scikit-image",
    "sympy", "networkx", "pillow", "opencv-python", "statsmodels",
    "seaborn", "bokeh", "plotly", "sqlalchemy", "beautifulsoup4",
    "lxml", "html5lib", "regex", "pyyaml", "jsonschema",
    "micropip", "pyodide-http", "ssl", "hashlib",
    "astropy", "biopython", "shapely", "geopandas", "fiona",
    "numba", "cffi", "cryptography", "msgpack",
    "pywavelets", "imageio", "h5py", "zarr",
    "xarray", "dask", "cloudpickle",
    "ujson", "orjson", "ruamel.yaml",
    "pytest", "hypothesis", "packaging",
    "pytz", "python-dateutil", "six",
])


def _check_package(name: str) -> tuple[str, bool, str]:
    """Check if a package is importable. Returns (name, available, version)."""
    # Handle packages where import name differs from pip name
    _IMPORT_MAP = {"pillow": "PIL", "scikit-learn": "sklearn", "scikit-image": "skimage",
                   "beautifulsoup4": "bs4", "opencv-python": "cv2", "textual-image": "textual_image",
                   "textual-image-web": "textual_image_web", "python-dateutil": "dateutil"}
    import_name = _IMPORT_MAP.get(name, name.replace("-", "_").split("[")[0])
    try:
        mod = importlib.import_module(import_name)
        ver = getattr(mod, "__version__", "")
        return (name, True, ver)
    except ImportError:
        return (name, False, "")


def list_local_packages() -> list[tuple[str, bool, str]]:
    """Check which common scientific packages are installed locally."""
    packages = [
        "numpy", "scipy", "pandas", "matplotlib", "pillow",
        "scikit-learn", "scikit-image", "sympy", "networkx",
        "seaborn", "bokeh", "plotly", "statsmodels",
        "numba", "imageio", "h5py", "xarray",
        "textual", "textual-image", "textual-image-web",
        "rich", "IPython", "jupyter",
    ]
    return [_check_package(p) for p in packages]


def list_source_packages(search_dirs: list[Path] | None = None) -> list[tuple[str, Path]]:
    """Find Python packages in source directories (editable installs, local projects).

    Looks for directories containing __init__.py or pyproject.toml
    in common locations and any provided search_dirs.
    """
    if search_dirs is None:
        search_dirs = []

    # Add common locations
    cwd = Path.cwd()
    search_dirs = [cwd] + list(search_dirs)

    # Also check parent of cwd for sibling projects
    if cwd.parent.exists():
        search_dirs.append(cwd.parent)

    found = []
    seen = set()

    for base in search_dirs:
        if not base.exists():
            continue
        for child in sorted(base.iterdir()):
            if not child.is_dir() or child.name.startswith("."):
                continue
            # Check for Python package markers
            has_init = (child / "__init__.py").exists()
            has_pyproject = (child / "pyproject.toml").exists()
            has_setup = (child / "setup.py").exists() or (child / "setup.cfg").exists()
            has_src = (child / "src").is_dir()

            if has_pyproject or has_setup or has_src:
                key = child.resolve()
                if key not in seen:
                    seen.add(key)
                    found.append((child.name, child.resolve()))

    return found


def print_package_report(pyodide: bool = False) -> None:
    """Print a formatted package availability report."""
    print("\n\033[1;36m=== Local Python Packages ===\033[0m\n")

    for name, available, version in list_local_packages():
        if available:
            ver_str = f" ({version})" if version else ""
            print(f"  \033[32m+\033[0m {name}{ver_str}")
        else:
            print(f"  \033[31m-\033[0m {name}")

    print("\n\033[1;36m=== Source Code Projects ===\033[0m\n")
    sources = list_source_packages()
    if sources:
        for name, path in sources:
            print(f"  \033[33m>\033[0m {name}  \033[2m{path}\033[0m")
    else:
        print("  (none found in current directory)")

    if pyodide:
        print("\n\033[1;36m=== Pyodide Packages (browser Python) ===\033[0m\n")
        # Check which pyodide packages we also have locally
        local_names = {n for n, a, _ in list_local_packages() if a}
        for pkg in PYODIDE_PACKAGES:
            import_name = pkg.replace("-", "_")
            if import_name in local_names or pkg in local_names:
                print(f"  \033[32m+\033[0m {pkg}  (also local)")
            else:
                print(f"  \033[2m  {pkg}\033[0m")

    print()


def _file_io_setup_code() -> str:
    """Generate startup code for file import/export helpers."""
    return '''
import base64 as _b64, io as _io, os as _os
from pathlib import Path as _Path

def __tiw_import__(filename, b64_data):
    """Called by browser JS when user drops a file onto the terminal."""
    raw = _b64.b64decode(b64_data)
    # Security: sanitize filename, prevent path traversal
    safe_name = _Path(filename).name  # strip directory components
    if not safe_name or safe_name.startswith("."):
        print(f"Rejected unsafe filename: {filename}")
        return
    # Limit file size (50MB)
    if len(raw) > 50 * 1024 * 1024:
        print(f"Rejected: file too large ({len(raw)} bytes, max 50MB)")
        return
    dest = _Path("imports") / safe_name
    dest.parent.mkdir(exist_ok=True)
    dest.write_bytes(raw)
    print(f"Imported {filename} ({len(raw)} bytes) -> {dest.resolve()}")
    # Auto-detect and load into namespace
    ext = dest.suffix.lower()
    if ext in (".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".gif"):
        try:
            from PIL import Image
            globals()["img"] = Image.open(dest)
            print(f"  -> loaded as `img` (PIL Image {globals()['img'].size})")
        except Exception:
            pass
    elif ext in (".csv", ".tsv"):
        try:
            import pandas as pd
            sep = "\\t" if ext == ".tsv" else ","
            globals()["df"] = pd.read_csv(dest, sep=sep)
            print(f"  -> loaded as `df` (DataFrame {globals()['df'].shape})")
        except Exception:
            pass
    elif ext in (".npy", ".npz"):
        try:
            import numpy as np
            globals()["arr"] = np.load(dest)
            print(f"  -> loaded as `arr`")
        except Exception:
            pass
    elif ext == ".json":
        try:
            import json
            globals()["data"] = json.loads(raw)
            print(f"  -> loaded as `data`")
        except Exception:
            pass

def export(obj, filename=None, fmt=None):
    """Export data from the shell.

    Works in both terminal and web PWA mode.

    Examples:
        export(plt.gcf(), "plot.png")      # matplotlib figure
        export(img, "photo.png")            # PIL image
        export(df, "data.csv")              # pandas DataFrame
        export(arr, "array.npy")            # numpy array
        export({"key": "val"}, "data.json") # dict as JSON
        export("hello", "note.txt")         # plain text
    """
    from PIL import Image
    import numpy as np

    buf = _io.BytesIO()

    if hasattr(obj, "savefig"):  # matplotlib figure
        filename = filename or "figure.png"
        fmt = fmt or filename.rsplit(".", 1)[-1]
        obj.savefig(buf, format=fmt, dpi=150, bbox_inches="tight")
    elif isinstance(obj, Image.Image):
        filename = filename or "image.png"
        fmt = fmt or filename.rsplit(".", 1)[-1]
        obj.save(buf, format=fmt.upper())
    elif isinstance(obj, np.ndarray):
        filename = filename or "array.npy"
        np.save(buf, obj)
    elif hasattr(obj, "to_csv"):  # pandas DataFrame
        filename = filename or "data.csv"
        buf = _io.StringIO()
        obj.to_csv(buf, index=False)
        buf = _io.BytesIO(buf.getvalue().encode())
    elif isinstance(obj, (dict, list)):
        import json
        filename = filename or "data.json"
        buf = _io.BytesIO(json.dumps(obj, indent=2, default=str).encode())
    elif isinstance(obj, str):
        filename = filename or "text.txt"
        buf = _io.BytesIO(obj.encode())
    elif isinstance(obj, bytes):
        filename = filename or "data.bin"
        buf = _io.BytesIO(obj)
    else:
        print(f"Don't know how to export {type(obj).__name__}")
        return

    buf.seek(0)
    data = buf.read()

    # Try web export (via meta channel)
    _exported_web = False
    try:
        if _os.environ.get("TEXTUAL_WEB_MODE") == "1":
            from textual.app import App
            # If we have access to the driver, send via meta
            pass  # TODO: needs app reference
    except Exception:
        pass

    # Always save locally
    _Path(filename).write_bytes(data)
    print(f"Exported -> {_Path(filename).resolve()} ({len(data)} bytes)")
'''


def launch_shell(
    extra_imports: list[str] | None = None,
    pyodide: bool = False,
    list_packages: bool = False,
    env: dict[str, str] | None = None,
) -> None:
    """Launch an IPython shell with inline image display activated.

    Args:
        extra_imports: Additional modules to auto-import.
        pyodide: Show Pyodide package list.
        list_packages: Show package availability report.
        env: Additional environment variables to set.
    """
    # Set custom environment variables
    if env:
        for k, v in env.items():
            os.environ[k] = v

    if list_packages or pyodide:
        print_package_report(pyodide=pyodide)

    # Prepare startup code
    startup_lines = [
        "from textual_image_web.ipython import activate; activate()",
        "import numpy as np",
    ]

    # Try to import common packages
    for pkg in ["matplotlib.pyplot as plt", "PIL.Image as Image"]:
        mod = pkg.split(".")[0].split(" ")[0]
        try:
            importlib.import_module(mod)
            startup_lines.append(f"import {pkg}")
        except ImportError:
            pass

    if extra_imports:
        startup_lines.extend(extra_imports)

    startup_code = "; ".join(startup_lines)

    try:
        from IPython import start_ipython

        banner = (
            "\033[1;35mtextual-image-web shell\033[0m\n"
            "Images display inline. Try: plt.plot([1,4,9]); plt.show()\n"
            "Drag files onto terminal to import. Use export(obj, 'file.ext') to save.\n"
        )

        start_ipython(argv=[
            "--no-banner",
            f"--InteractiveShellApp.exec_lines=[{startup_code!r}, {_file_io_setup_code()!r}]",
            f"--TerminalInteractiveShell.banner1={banner}",
        ])

    except ImportError:
        print("IPython not installed. Install with: pip install ipython")
        print("Falling back to standard Python shell...\n")

        import code
        ns = {"__name__": "__main__"}
        exec(startup_code, ns)
        exec(_file_io_setup_code(), ns)
        code.interact(
            banner="textual-image-web shell (no IPython)\n",
            local=ns,
        )


def main() -> None:
    """CLI entry point."""
    import argparse

    parser = argparse.ArgumentParser(
        description="Interactive Python shell with inline image display",
    )
    parser.add_argument(
        "--list-packages", "-l",
        action="store_true",
        help="Show available packages before starting shell",
    )
    parser.add_argument(
        "--pyodide-packages", "-p",
        action="store_true",
        help="Also show Pyodide (browser Python) package list",
    )
    parser.add_argument(
        "--no-shell",
        action="store_true",
        help="Just print package info, don't start shell",
    )
    parser.add_argument(
        "--import", "-i",
        dest="extra_imports",
        action="append",
        default=[],
        help="Additional import statement to run at startup",
    )
    parser.add_argument(
        "--env", "-e",
        action="append",
        default=[],
        metavar="KEY=VALUE",
        help="Set environment variable (e.g. --env DATA_DIR=/tmp/data)",
    )
    parser.add_argument(
        "--web", "-w",
        action="store_true",
        help="Serve as PWA via ImageServer (browser mode)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8000,
        help="Port for web mode (default: 8000)",
    )

    args = parser.parse_args()

    # Parse --env KEY=VALUE pairs
    env_vars = {}
    for item in args.env:
        if "=" in item:
            k, v = item.split("=", 1)
            env_vars[k] = v
        else:
            parser.error(f"--env must be KEY=VALUE, got: {item}")

    if args.no_shell:
        print_package_report(pyodide=args.pyodide_packages)
    elif args.web:
        # Serve the shell as a PWA via ImageServer
        import shlex
        import sys

        from textual_image_web.serve import ImageServer

        # Build the command to run in the subprocess
        shell_cmd = f"{sys.executable} -m textual_image_web.shell"
        if args.list_packages:
            shell_cmd += " -l"
        for imp in args.extra_imports:
            shell_cmd += f" -i {shlex.quote(imp)}"
        for ev in args.env:
            shell_cmd += f" -e {shlex.quote(ev)}"

        server = ImageServer(
            shell_cmd,
            host="localhost",
            port=args.port,
            title="TIW Python Shell",
        )
        server.file_import = True
        server.serve()
    else:
        launch_shell(
            extra_imports=args.extra_imports,
            pyodide=args.pyodide_packages,
            list_packages=args.list_packages,
            env=env_vars,
        )


if __name__ == "__main__":
    main()
