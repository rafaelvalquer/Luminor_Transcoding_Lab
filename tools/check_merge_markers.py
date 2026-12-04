"""Reject Git conflict markers while allowing Markdown setext headings."""

import subprocess


if __name__ == '__main__':
    checks = [(r'^(<{7}|>{7}|[|]{7})([[:space:]]|$)', []),
              (r'^={7}[[:space:]]*$', ['*.c', '*.cpp', '*.h', '*.hpp', '*.py', '*.cmake',
                                        'CMakeLists.txt', '*.js', '*.yml', '*.yaml'])]
    for pattern, paths in checks:
        result = subprocess.run(['git', 'grep', '-I', '-n', '-E', pattern, '--', *paths])
        if result.returncode == 0:
            raise SystemExit('Unresolved Git conflict markers found')
        if result.returncode != 1:
            raise SystemExit(result.returncode)
