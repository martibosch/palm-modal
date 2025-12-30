"""PALM model."""

import pathlib
import subprocess
from os import environ, path

import modal

APP_NAME = "palm"
PALM_REPO_RELEASE_TAR = "https://gitlab.palm-model.org/releases/palm_model_system/-/archive/master/palm_model_system-master.tar"

PALM_PATH: pathlib.Path = pathlib.Path("/palm")
PALM_INSTALL_PREFIX_PATH = PALM_PATH / "palm"
palm_volume: modal.Volume = modal.Volume.from_name("palm", create_if_missing=True)

image = (
    # base image
    modal.Image.debian_slim(python_version="3.11")
    # install system requirements
    .apt_install(
        # to download palm repo
        "wget",
        # from palm repo
        "gfortran",
        "g++",
        "make",
        "cmake",
        "coreutils",
        "libopenmpi-dev",
        "openmpi-bin",
        "libnetcdff-dev",
        "netcdf-bin",
        "libfftw3-dev",
        "python3-pip",
        "python3-pyqt5",
        "flex",
        "bison",
    )
)

app = modal.App(
    APP_NAME,
)


@app.function(
    image=image,
    volumes={PALM_PATH: palm_volume},
    # env={"install_prefix": str(PALM_INSTALL_PREFIX_PATH)},
    timeout=600,
)
def build_palm() -> None:
    """Build PALM."""
    # # download PALM repo
    # .run_commands(
    #     f"wget {PALM_REPO_RELEASE_TAR}",
    #     "tar -xvf palm_model_system-master.tar",
    #     "rm palm_model_system-master.tar",
    #     # f"mv palm_model_system-master {PALM_REPO_PATH}",
    # )
    # .pip_install_from_requirements(
    #     requirements_txt=pathlib.Path("palm_model_system-master") / "requirements.txt"
    # )
    palm_tar_filename = path.basename(PALM_REPO_RELEASE_TAR)
    palm_tar_path = PALM_PATH / palm_tar_filename
    palm_repo_path = PALM_PATH / path.splitext(palm_tar_filename)[0]

    if not path.exists(PALM_INSTALL_PREFIX_PATH):
        # if `palm_install_prefix_path` exists, palm should be already installed
        if not path.exists(palm_repo_path):
            subprocess.run(
                ["wget", PALM_REPO_RELEASE_TAR, "-O", palm_tar_path],
                check=True,
            )
            subprocess.run(
                ["tar", "-xvf", palm_tar_path, "-C", PALM_PATH],
                check=True,
            )
            subprocess.run(
                ["rm", palm_tar_path],
                check=True,
            )

        subprocess.run(
            [
                "uv",
                "pip",
                "install",
                "--system",
                "-r",
                palm_repo_path / "requirements.txt",
            ],
            check=True,
        )

        subprocess.run(
            ["bash", palm_repo_path / "install", "-p", PALM_INSTALL_PREFIX_PATH],
            check=True,
        )


@app.function(
    image=image,
    volumes={PALM_PATH: palm_volume},
    # env={"PATH": f"{str(PALM_INSTALL_PREFIX_PATH)}/bin:$PATH"},
)
def run_palm() -> None:
    """Run PALM."""
    env = environ.copy()
    # subprocess.run(["which", "python"])
    env["PATH"] = str(PALM_INSTALL_PREFIX_PATH / "bin") + ":" + env["PATH"]
    if not path.exists(PALM_INSTALL_PREFIX_PATH):
        print("No PALM installation found, building...")
        build_palm()
    else:
        print(f"Found PALM installation at {PALM_INSTALL_PREFIX_PATH}")
    proc = subprocess.Popen(
        ["palmtest", "--cases", "urban_environment_restart", "--cores", "4"],
        cwd=PALM_INSTALL_PREFIX_PATH,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
        env=env,
    )
    lines = []
    for line in iter(proc.stdout.readline, ""):
        lines.append(line.rstrip("\n"))
    proc.wait()
    if proc.returncode != 0:
        raise RuntimeError(
            f"`palmrun` exited with status {proc.returncode}\n" + "\n".join(lines)
        )
    return "\n".join(lines)
