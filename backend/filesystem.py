"""Bounded handling of transient Windows file locks, without copying or replacing scans."""
import time


def rename_new(source, target):
    delays = (0.05, 0.1, 0.2, 0.4)
    for attempt in range(len(delays) + 1):
        if target.exists():
            raise FileExistsError(f'Refusing to replace existing upload target: {target.name}')
        try:
            source.rename(target)
            return
        except PermissionError as error:
            if getattr(error, 'winerror', None) not in (5, 32, 33) or attempt == len(delays):
                raise
            time.sleep(delays[attempt])
