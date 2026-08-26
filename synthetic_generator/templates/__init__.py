from .aii_django_retrieval.template import AiiDjangoRetrievalTemplate
from .generic_python.template import GenericPythonTemplate


_TEMPLATES = {
    template.name: template
    for template in (
        GenericPythonTemplate(),
        AiiDjangoRetrievalTemplate(),
    )
}


def available_templates():
    return tuple(sorted(_TEMPLATES))


def get_template(name):
    try:
        return _TEMPLATES[name]
    except KeyError as exc:
        raise ValueError(f"Unknown template: {name}") from exc


__all__ = ["available_templates", "get_template"]
