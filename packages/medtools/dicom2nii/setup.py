from dunamai import Style, Version
from setuptools import setup

setup(
    name="nii2dcm",
    version=Version.from_git().serialize(metadata=False, style=Style.SemVer),
)
