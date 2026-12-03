from reqexpand.cli import main


def test_cli_prints_expanded_requirements(capsys):
    code = main(
        [
            "--name",
            "my-app",
            "--extra",
            "win=pywin32>=306",
            "my-app[win]; sys_platform == 'win32'",
        ]
    )
    assert code == 0
    assert capsys.readouterr().out.strip() == 'pywin32>=306; sys_platform == "win32"'


def test_cli_repeats_extra_to_add_dependencies(capsys):
    code = main(
        [
            "--name",
            "my-app",
            "--extra",
            "win=pywin32>=306",
            "--extra",
            "win=colorama",
            "my-app[win]",
        ]
    )
    assert code == 0
    assert capsys.readouterr().out.splitlines() == ["pywin32>=306", "colorama"]


def test_cli_reports_unknown_extra(capsys):
    code = main(["--name", "my-app", "my-app[win]"])
    assert code == 1
    assert "unknown extra 'win'" in capsys.readouterr().err


def test_cli_rejects_malformed_extra():
    try:
        main(["--name", "my-app", "--extra", "win", "my-app"])
    except SystemExit as exc:
        assert exc.code == 2
    else:
        raise AssertionError("expected argparse to exit")
