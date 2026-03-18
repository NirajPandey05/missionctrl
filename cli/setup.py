from setuptools import setup, find_packages

setup(
    name="missionctrl",
    version="2.0.0",
    packages=find_packages(),
    py_modules=["missionctrl"],
    install_requires=["jsonschema>=4.0"],
    entry_points={
        "console_scripts": [
            "missionctrl=missionctrl:main",
        ],
    },
    python_requires=">=3.8",
)
