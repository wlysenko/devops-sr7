"""Testinfra: запуск з --hosts=docker://<контейнер>."""


def test_data_dir_owned_by_app(host):
    data = host.file("/data")
    assert data.is_directory
    assert data.user == "app"


def test_database_created(host):
    assert host.file("/data/submissions.db").exists


def test_runs_as_non_root(host):
    assert host.user().name == "app"
