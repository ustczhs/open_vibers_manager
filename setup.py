from setuptools import find_packages, setup

setup(
    name="open-vibers-manager",
    version="0.1.0",
    package_dir={"": "src"},
    packages=find_packages(where="src"),
    include_package_data=True,
    package_data={"open_vibers": ["web/*"]},
    install_requires=[
        "fastapi>=0.110",
        "uvicorn[standard]>=0.27",
        "pydantic>=2.0",
        "pyyaml>=6.0",
        "apscheduler>=3.10",
        "watchdog>=4.0",
        "httpx>=0.27",
        "python-dotenv>=1.0",
    ],
    entry_points={
        "console_scripts": [
            "open-vibers=open_vibers.main:main",
        ],
    },
    python_requires=">=3.10",
)
