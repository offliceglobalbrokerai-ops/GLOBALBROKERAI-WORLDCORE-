"""Read-only local inventory of the WORLD CORE X checkout and its submodules."""
import argparse
import ast
import configparser
import json
import subprocess
from pathlib import Path


def submodules(root):
    config = configparser.ConfigParser(interpolation=None)
    config.read(root / '.gitmodules', encoding='utf-8')
    entries = []
    for section in config.sections():
        if not section.startswith('submodule '):
            continue
        entries.append({'name': section[11:].strip('"'), 'path': config.get(section, 'path'), 'url': config.get(section, 'url'), 'branch': config.get(section, 'branch', fallback='unspecified')})
    return entries


def git(root, *args):
    result = subprocess.run(['git', '-C', str(root), *args], capture_output=True, text=True, timeout=20, check=False)
    return result.stdout.strip() if result.returncode == 0 else None


def inspect(root, max_files=10000):
    if not (root / '.gitmodules').is_file():
        raise ValueError('Run from the parent repository containing .gitmodules')
    modules = []
    for entry in submodules(root):
        path = (root / entry['path']).resolve()
        # Never traverse paths outside the checkout.
        if not path.is_relative_to(root.resolve()):
            entry['status'] = 'invalid_path'
        elif not path.is_dir() or git(path, 'rev-parse', '--is-inside-work-tree') != 'true':
            entry['status'] = 'not_initialized'
        else:
            entry['status'] = 'available'
            entry['commit'] = git(path, 'rev-parse', 'HEAD')
            names = git(path, 'ls-files', '--cached')
            entry['tracked_files'] = [] if names is None else names.splitlines()[:max_files]
            entry['truncated'] = names is not None and len(names.splitlines()) > max_files
            entry['python_functions'] = []
            for name in entry['tracked_files']:
                file = (path / name).resolve()
                if not file.is_relative_to(path) or file.is_symlink() or file.suffix != '.py' or not file.is_file() or file.stat().st_size > 500000:
                    continue
                try:
                    tree = ast.parse(file.read_text(encoding='utf-8'))
                    for node in ast.walk(tree):
                        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                            entry['python_functions'].append({'file': name, 'name': node.name, 'line': node.lineno, 'kind': type(node).__name__})
                except (SyntaxError, UnicodeError, OSError):
                    pass
        modules.append(entry)
    return {'schema_version': 1, 'parent': root.name, 'submodule_count': len(modules), 'modules': modules}


def main():
    parser = argparse.ArgumentParser(description='Read-only WORLD CORE X source inventory; no network access or edits')
    parser.add_argument('root', nargs='?', default='.')
    parser.add_argument('--output', default='-', help='JSON output path or - for stdout')
    args = parser.parse_args()
    try:
        report = inspect(Path(args.root).resolve())
    except (ValueError, OSError) as exc:
        parser.exit(2, f'Inventory failed: {exc}\n')
    text = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output == '-':
        print(text)
    else:
        Path(args.output).write_text(text + '\n', encoding='utf-8')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
