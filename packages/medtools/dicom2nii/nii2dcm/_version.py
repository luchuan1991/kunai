from dunamai import Style, Version

__version__ = Version.from_git().serialize(metadata=False, style=Style.SemVer)
