import base64
import json
import sys


def main():
    if sys.platform != 'win32':
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (256*1024*1024,)*2)
        resource.setrlimit(resource.RLIMIT_CPU, (12,12))
        resource.setrlimit(resource.RLIMIT_CORE, (0,0))
    from .file_import import spreadsheet
    try:
        values = json.loads(sys.stdin.buffer.read(3*1024*1024))
        result = spreadsheet(base64.b64decode(values['content'], validate=True), values['suffix'], values['sheet'], values['header_row'])
    except ValueError as error:
        result = dict(error=str(error))
    except Exception:
        result = dict(error='Cannot read this workbook. Use an unencrypted bank export or save its transaction sheet as CSV.')
    sys.stdout.write(json.dumps(result))


if __name__ == '__main__':
    main()
