from typing import List, Set, Mapping, Any

from .header import (
    process_header,
    HeaderInfo,
    ClassInfo,
    ClassTemplateInfo,
    TypedefInfo,
    FunctionInfo,
    EnumInfo,
)
from logzero import logger
from toposort import toposort_flatten

from path import Path


class ModuleInfo(object):
    """Container for the whole module"""

    prefix: str
    name: str
    headers: List[HeaderInfo]

    classes: List[ClassInfo]
    class_dict: Mapping[str, str]
    classinfo_dict: Mapping[str, ClassInfo]
    class_templates: List[ClassTemplateInfo]
    class_template_dict: Mapping[str, str]
    typedefs: List[TypedefInfo]
    typedef_dict: Mapping[str, str]
    enums: List[EnumInfo]
    enum_dict: Mapping[str, str]
    functions: List[FunctionInfo]
    operators: List[FunctionInfo]
    exceptions: List[Any]

    dependencies: Set[Any]
    dependencies_headers: Set[str]

    namespaces: Set[str]

    def get_module_name(self, x):

        return Path(x).splitpath()[-1].split(".")[0].split("_")[0]

    def __init__(self, name, prefix, paths, module_names, settings, target_platform):

        self.prefix = prefix
        self.name = name
        self.headers = []

        logger.debug("Processing headers")

        for p in paths:
            logger.debug(p)
            self.headers.append(
                process_header(p, prefix, settings, name, target_platform)
            )

        self.classes = []
        self.class_dict = {}
        self.class_templates = []
        self.class_template_dict = {}
        self.typedefs = []
        self.typedef_dict = {}
        self.enums = []
        self.enum_dict = {}
        self.functions = []
        self.operators = []
        self.exceptions = []
        self.dependencies = set()
        self.dependencies_headers = set()
        self.namespaces = set()

        for h in self.headers:
            self.classes.extend(h.classes.values())
            self.class_templates.extend(h.class_templates.values())
            self.typedefs.extend(h.typedefs)
            self.enums.extend(h.enums)
            self.enum_dict.update(h.enum_dict)
            self.functions.extend(h.functions)
            self.operators.extend(h.operators)
            self.class_dict.update(h.class_dict)
            self.class_template_dict.update(h.class_template_dict)
            self.typedef_dict.update(h.typedef_dict)
            self.dependencies_headers.update(h.dependencies)
            self.namespaces.update(h.namespaces)

        # deduplicate typedefs
        all_typedefs = {t.type: t for t in self.typedefs}
        self.typedefs = list(all_typedefs.values())

        # deduplicate per header too
        for h in self.headers:
            header_typedefs = {}

            for t in h.typedefs:
                header_typedefs[t.type] = t

            h.typedefs = list(header_typedefs.values())

        # update inner classes declarations with "free" inner classes definitions
        all_inner = {}

        def _update_inner(cls):

            for inner in cls.classes:
                all_inner[inner.name] = inner
                _update_inner(inner)

        for cls in self.classes:
            _update_inner(cls)

        # update inner defs and get rid of the "free" ClassInfo objects
        classes_new = []

        for cls in self.classes:
            if cls.name in all_inner:
                all_inner[cls.name].extend_definition(cls)
            else:
                classes_new.append(cls)

        self.classes = classes_new

        # collect all ClassInfo objects into a dict
        self.classinfo_dict = {} 
        classinfo_dict = self.classinfo_dict

        def _update_classinfo_dict(parent):

            for cls in parent.classes:
                classinfo_dict[cls.name] = cls
                _update_classinfo_dict(cls)

        _update_classinfo_dict(self)

        # clean up dependencies
        dependencies_clean = set()
        for d in self.dependencies_headers:
            name = self.get_module_name(d)
            if name in module_names:
                dependencies_clean.add(name)

        self.dependencies_headers = dependencies_clean - {self.name}

        self.sort_classes()

    def sort_classes(self):

        class_dict = {c.name: c for c in self.classes}
        dag = {
            c.name: set(s for s in c.superclass if s in class_dict)
            for c in self.classes
        }

        self.classes = [class_dict[el] for el in toposort_flatten(dag)]


if __name__ == "__main__":

    from os import getenv
    from .utils import init_clang

    init_clang()

    conda_prefix = Path(getenv("CONDA_PREFIX"))
    p = Path(conda_prefix / "include" / "opencascade")

    gp = ModuleInfo("gp", p, p.files("gp_*.hxx"))
    for el in [Path(el).split()[-1] for el in gp.dependencies]:
        print(el)

    TColStd = ModuleInfo("TColStd", p, p.files("TColStd_*.hxx"))
    for el in [Path(el).split()[-1] for el in gp.dependencies]:
        print(el)

    Standard = ModuleInfo("Standard", p, p.files("Standard_*.hxx"))
    for el in [Path(el).split()[-1] for el in gp.dependencies]:
        print(el)
