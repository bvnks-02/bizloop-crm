"""bizloop-mcp-setup: config files are merged, never clobbered."""
import json

from bizloop_mcp import setup_cli

CMD = ['/home/amina/.local/bin/bizloop-mcp']
ENV = {'BIZLOOP_USERNAME': 'amina', 'BIZLOOP_PASSWORD_FILE': '/home/amina/.config/bizloop/password'}


def test_source_points_at_the_mcp_folder():
    assert setup_cli.source('v1') == 'git+ssh://git@github.com/bvnks-02/bizloop-crm.git@v1#subdirectory=mcp'


def test_mcp_servers_merge_keeps_other_servers_and_backs_up(tmp_path):
    cfg = tmp_path / 'mcp.json'
    cfg.write_text(json.dumps({'mcpServers': {'other': {'command': 'x'}}, 'theme': 'dark'}))
    setup_cli.merge_mcp_servers(cfg, CMD, ENV)
    data = json.loads(cfg.read_text())
    assert data['theme'] == 'dark' and 'other' in data['mcpServers']
    assert data['mcpServers']['bizloop'] == {'command': CMD[0], 'args': CMD[1:], 'env': ENV}
    assert (tmp_path / 'mcp.json.bak-bizloop').exists()


def test_files_with_comments_are_left_alone(tmp_path):
    cfg = tmp_path / 'opencode.json'
    cfg.write_text('{ // comment\n "mcp": {} }')
    assert 'skipped' in setup_cli.merge_opencode(cfg, CMD, ENV)
    assert cfg.read_text().startswith('{ // comment')


def test_opencode_block(tmp_path):
    cfg = tmp_path / 'opencode.json'
    setup_cli.merge_opencode(cfg, CMD, ENV)
    entry = json.loads(cfg.read_text())['mcp']['bizloop']
    assert entry == {'type': 'local', 'command': CMD, 'environment': ENV, 'enabled': True, 'protocol': 'legacy'}


def test_codex_appends_once(tmp_path):
    import tomllib
    cfg = tmp_path / 'config.toml'
    cfg.write_text('model = "o4"\n')
    setup_cli.merge_codex(cfg, CMD, ENV)
    assert 'skipped' in setup_cli.merge_codex(cfg, CMD, ENV)
    data = tomllib.loads(cfg.read_text())
    assert data['model'] == 'o4'
    assert data['mcp_servers']['bizloop'] == {'command': CMD[0], 'args': CMD[1:], 'env': ENV}


def test_password_file_is_private(tmp_path, monkeypatch):
    monkeypatch.setenv('XDG_CONFIG_HOME', str(tmp_path))
    path = setup_cli.save_password('s3cret')
    assert path.read_text() == 's3cret' and oct(path.stat().st_mode & 0o777) == '0o600'


def test_token_file_is_private(tmp_path, monkeypatch):
    monkeypatch.setenv('XDG_CONFIG_HOME', str(tmp_path))
    path = setup_cli.save_token('bzl_s3cret')
    assert path.name == 'token'
    assert path.read_text() == 'bzl_s3cret' and oct(path.stat().st_mode & 0o777) == '0o600'
