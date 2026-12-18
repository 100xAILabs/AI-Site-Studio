from app.services.generated_api_contract import (
    backend_dependency_issues, backend_security_issues, reconcile_model_imports,
)


def test_singular_imports_are_reconciled_without_renaming_definitions():
    files = {
        "backend/app/models.py": (
            "class ContactInquiries: pass\nclass DemoRequests: pass\n"
            "class CareerApplications: pass\nclass Newsletters: pass\n"
        ),
        "backend/app/schemas.py": "class ContactInquiriesCreate: pass\n",
        "backend/app/routes/stats.py": (
            "from app.models import ContactInquiry, DemoRequest, CareerApplication, Newsletter\n"
            "from app.schemas import ContactInquiryCreate as Payload\n"
        ),
    }
    repaired, fixes, issues = reconcile_model_imports(files)
    route = repaired["backend/app/routes/stats.py"]
    assert "ContactInquiries as ContactInquiry" in route
    assert "DemoRequests as DemoRequest" in route
    assert "CareerApplications as CareerApplication" in route
    assert "Newsletters as Newsletter" in route
    assert "ContactInquiriesCreate as Payload" in route
    assert len(fixes) == 5 and not issues
    assert reconcile_model_imports(repaired)[1:] == ([], [])


def test_unknown_import_is_reported_without_guessing():
    files = {
        "app/models.py": "class ContactInquiries: pass\n",
        "app/routes/stats.py": "from app.models import Invoice\n",
    }
    repaired, fixes, issues = reconcile_model_imports(files)
    assert repaired == files and not fixes
    assert issues[0]["message"] == "app.models does not export Invoice."


def test_missing_runtime_dependencies_and_fake_auth_are_reported():
    files = {
        "backend/requirements.txt": "fastapi>=0.110\npython-jose>=3\n",
        "backend/app/schemas.py": "from pydantic import EmailStr\nclass User:\n    email: EmailStr\n",
        "backend/app/routes/auth.py": (
            'import jwt\nSECRET_KEY = "hardcoded"\n'
            'def login():\n    return {"access_token": "token"}\n'
        ),
    }
    dependencies = backend_dependency_issues(files)
    assert any("email-validator" in issue["message"] for issue in dependencies)
    assert any("pyjwt" in issue["message"] for issue in dependencies)
    assert len(backend_security_issues(files)) == 2
