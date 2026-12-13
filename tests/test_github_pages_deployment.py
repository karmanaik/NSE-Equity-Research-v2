from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github/workflows/deploy-pages.yml"
DOC = ROOT / "docs/GITHUB_PAGES_DEPLOYMENT_BUILD_45.md"


def test_pages_workflow_uses_application_source_and_persisted_data_branch():
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "branches: [main, data]" in text
    assert "ref: main" in text
    assert "ref: data" in text
    assert "persisted/dashboard-data.json" in text
    assert "public/data/dashboard.json" in text


def test_pages_workflow_uses_official_pages_deployment_actions():
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "actions/configure-pages@v5" in text
    assert "actions/upload-pages-artifact@v3" in text
    assert "actions/deploy-pages@v4" in text
    assert "pages: write" in text
    assert "id-token: write" in text


def test_pages_documentation_discloses_static_hosting_and_setup():
    text = DOC.read_text(encoding="utf-8")
    assert "Settings → Pages" in text
    assert "does not execute Python" in text
    assert "public" in text.lower()
    assert "Yahoo" in text
