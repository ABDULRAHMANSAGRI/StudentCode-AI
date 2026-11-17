
import ast


READ_METHODS = {
    "get", "filter", "exclude", "count", "exists",
    "first", "last", "aggregate", "all",
}

WRITE_METHODS = {
    "save", "create", "update", "delete", "bulk_create",
    "bulk_update",
}

EAGER_METHODS = {"select_related", "prefetch_related"}


class DjangoAnalyzer(ast.NodeVisitor):

    def __init__(self):
        self.findings = []
        self.finding_keys = set()
        self.functions = []
        self.classes = []
        self.imports = []

        self.loop_depth = 0
        self.loop_variables = []
        self.current_function = None
        self.queryset_variables = set()

    def add_finding(self, category, severity, message, node):
        key = (category, message, node.lineno)

        if key not in self.finding_keys:
            self.finding_keys.add(key)
            self.findings.append({
                "category": category,
                "severity": severity,
                "message": message,
                "line": node.lineno,
            })

    def visit_FunctionDef(self, node):
        previous = self.current_function
        self.current_function = node.name

        self.functions.append({
            "name": node.name,
            "line": node.lineno,
        })

        self.generic_visit(node)
        self.current_function = previous

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_ClassDef(self, node):
        self.classes.append({
            "name": node.name,
            "line": node.lineno,
        })
        self.generic_visit(node)

    def visit_Import(self, node):
        for alias in node.names:
            self.imports.append(alias.name)

    def visit_ImportFrom(self, node):
        self.imports.append(node.module or "")

    def _is_queryset_expression(self, node):
        return (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr in {
                "all", "filter", "exclude", "select_related",
                "prefetch_related", "annotate", "order_by",
                "values", "values_list",
            }
        )

    def visit_Assign(self, node):
        if self._is_queryset_expression(node.value):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    self.queryset_variables.add(target.id)

        self.generic_visit(node)

    def visit_For(self, node):
        variable = (
            node.target.id
            if isinstance(node.target, ast.Name)
            else None
        )

        self.loop_depth += 1
        self.loop_variables.append(variable)

        if self._is_queryset_expression(node.iter):
            self.add_finding(
                "orm",
                "info",
                "Loop directly iterates over a Django QuerySet. "
                "Inspect related-object access for possible N+1 queries.",
                node,
            )

        elif (
            isinstance(node.iter, ast.Name)
            and node.iter.id in self.queryset_variables
        ):
            self.add_finding(
                "orm",
                "info",
                "Loop iterates over a variable assigned from a "
                "QuerySet expression. Inspect relationship access "
                "and eager-loading requirements.",
                node,
            )

        self.generic_visit(node)

        self.loop_variables.pop()
        self.loop_depth -= 1

    visit_AsyncFor = visit_For

    def visit_While(self, node):
        self.loop_depth += 1
        self.loop_variables.append(None)

        self.generic_visit(node)

        self.loop_variables.pop()
        self.loop_depth -= 1


    def visit_Call(self, node):
        if isinstance(node.func, ast.Attribute):
            method = node.func.attr

            if self.loop_depth > 0 and method in READ_METHODS:
                self.add_finding(
                    "orm_read",
                    "medium",
                    f"Potential repeated ORM read '{method}()' inside "
                    "a loop. Consider bulk retrieval or query restructuring.",
                    node,
                )

            if self.loop_depth > 0 and method in WRITE_METHODS:
                self.add_finding(
                    "orm_write",
                    "medium",
                    f"Database write operation '{method}()' occurs "
                    "inside a loop. Consider bulk operations where appropriate.",
                    node,
                )

            if method in EAGER_METHODS:
                self.add_finding(
                    "eager_loading",
                    "info",
                    f"{method}() is present. Verify that it matches "
                    "the relationship types being accessed.",
                    node,
                )

            # Visit the object on which the method is called,
            # but do not interpret the method name as a relationship.
            self.visit(node.func.value)

        else:
            self.visit(node.func)

        for argument in node.args:
            self.visit(argument)

        for keyword in node.keywords:
            self.visit(keyword.value)







    def visit_Attribute(self, node):
        if (
            isinstance(node.ctx, ast.Load)
            and isinstance(node.value, ast.Name)
            and self.loop_depth > 0
            and self.loop_variables
            and node.value.id == self.loop_variables[-1]
        ):
            self.add_finding(
                "relationship_candidate",
                "info",
                "Attribute accessed on the loop object. If this is a "
                "ForeignKey, reverse relation, or ManyToMany field, "
                "inspect select_related() or prefetch_related() requirements.",
                node,
            )

        self.generic_visit(node)



def analyze_django_code(source_code):
    if not isinstance(source_code, str):
        return {
            "status": "error",
            "error": "Source code must be a string.",
        }

    if not source_code.strip():
        return {
            "status": "error",
            "error": "Source code cannot be empty.",
        }

    try:
        tree = ast.parse(source_code)
    except SyntaxError as error:
        return {
            "status": "error",
            "error": "Python syntax error",
            "details": {
                "message": error.msg,
                "line": error.lineno,
                "column": error.offset,
            },
        }

    analyzer = DjangoAnalyzer()
    analyzer.visit(tree)

    return {
        "status": "success",
        "language": "python",
        "framework": "django",
        "summary": {
            "total_functions": len(analyzer.functions),
            "total_classes": len(analyzer.classes),
            "total_imports": len(analyzer.imports),
            "total_findings": len(analyzer.findings),
        },
        "structure": {
            "functions": analyzer.functions,
            "classes": analyzer.classes,
            "imports": analyzer.imports,
        },
        "findings": analyzer.findings,
        "limitations": [
            "Static AST analysis only; code is not executed.",
            "Database query counts are not measured.",
            "Relationship types cannot be reliably inferred "
            "from one source file.",
            "Findings are potential issues, not confirmed N+1 queries.",
            "Reverse ForeignKey and ManyToMany detection requires "
            "model-aware cross-file analysis.",
        ],
    }


def analyze_django_project_structure(file_paths):
    if not isinstance(file_paths, list):
        return {
            "status": "error",
            "error": "file_paths must be a list.",
        }

    files = set()

    for item in file_paths:
        if not isinstance(item, str):
            continue

        normalized = item.replace("\\", "/")

        if normalized.startswith("/") or ".." in normalized.split("/"):
            continue

        files.add(normalized)

    apps = set()

    for item in files:
        parts = item.split("/")

        if len(parts) >= 2 and parts[-1] == "models.py":
            apps.add(parts[-2])

    missing = []

    if "manage.py" not in files:
        missing.append("manage.py")

    return {
        "status": "success",
        "framework": "django",
        "summary": {
            "total_files": len(files),
            "detected_apps": len(apps),
        },
        "structure": {
            "apps": sorted(apps),
            "configuration_files": sorted(
                item for item in files
                if item.split("/")[-1] in {
                    "settings.py", "urls.py", "wsgi.py", "asgi.py"
                }
            ),
            "has_manage_py": "manage.py" in files,
        },
        "findings": [
            {
                "category": "structure",
                "severity": "medium",
                "message": f"Expected project file not found: {item}",
            }
            for item in missing
        ],
        "limitations": [
            "Analysis uses supplied file paths only.",
            "Application completeness cannot be proven from filenames.",
        ],
    }
