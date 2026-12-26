"""Bounded PDF extraction subprocess, stdin bytes / stdout JSON only."""
import json
import sys


def main():
    if sys.platform != 'win32':
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (256 * 1024 * 1024,) * 2)
        resource.setrlimit(resource.RLIMIT_CPU, (12, 12))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    from .hsbc_pdf import MAX_BYTES, extract
    raw = sys.stdin.buffer.read(MAX_BYTES + 1)
    try:
        if len(raw) > MAX_BYTES:
            raise ValueError('Upload one PDF of at most 2 MiB.')
        result = extract(raw)
    except ValueError as exc:
        result = {'error': str(exc)}
    except Exception:
        result = {'error': 'Cannot read this PDF. Use the original text-based supported bank statement.'}
    sys.stdout.write(json.dumps(result))


if __name__ == '__main__':
    main()
