
import ast


class PythonAnalyzer(ast.NodeVisitor):
    """
    Static Python analyzer.

    Examines Python source code without executing it.
    Complexity and performance results are heuristic estimates.
    """

    def __init__(self):
        self.functions = []
        self.classes = []
        self.imports = []
        self.findings = []

        self.function_complexity = {}
        self.function_loop_depth = {}
        self.function_while_loop = {}
        self.function_space_growth = {}
        self.function_comprehension = {}

        self.current_function = None
        self.loop_depth = 0
        self.while_depth = 0
        self.max_loop_depth = 0

        self.loop_call_stack = []
        self.finding_keys = set()

        # Track variables explicitly initialized with strings.
        self.string_variables = set()

    def add_finding(self, category, severity, message, line=None):
        key = (category, message, line)

        if key in self.finding_keys:
            return

        self.finding_keys.add(key)

        self.findings.append({
            "category": category,
            "severity": severity,
            "message": message,
            "line": line,
        })

    # --------------------------------------------------
    # FUNCTIONS AND CLASSES
    # --------------------------------------------------

    def visit_FunctionDef(self, node):
        previous_function = self.current_function
        previous_loop_depth = self.loop_depth
        previous_while_depth = self.while_depth
        previous_string_variables = self.string_variables

        self.current_function = node.name
        self.loop_depth = 0
        self.while_depth = 0
        self.string_variables = set()

        self.functions.append({
            "name": node.name,
            "line": node.lineno,
            "arguments": [
                arg.arg for arg in node.args.args
            ],
        })

        self.function_complexity[node.name] = {
            "time": "O(1) estimated",
            "space": "O(1) estimated auxiliary space",
            "loop_depth": 0,
        }

        self.function_loop_depth[node.name] = 0
        self.function_while_loop[node.name] = False
        self.function_space_growth[node.name] = False
        self.function_comprehension[node.name] = False

        self.generic_visit(node)

        self.current_function = previous_function
        self.loop_depth = previous_loop_depth
        self.while_depth = previous_while_depth
        self.string_variables = previous_string_variables

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_ClassDef(self, node):
        self.classes.append({
            "name": node.name,
            "line": node.lineno,
        })

        self.generic_visit(node)

    # --------------------------------------------------
    # VARIABLE TYPE HINTS FOR STRING CONCATENATION
    # --------------------------------------------------

    def _is_string_expression(self, node):
        """
        Conservatively identify expressions that are clearly strings.

        This is not full Python type inference.
        """

        if isinstance(node, ast.Constant):
            return isinstance(node.value, str)

        if isinstance(node, ast.JoinedStr):
            return True

        if isinstance(node, ast.Name):
            return node.id in self.string_variables

        if isinstance(node, ast.Call):
            return (
                isinstance(node.func, ast.Name)
                and node.func.id == "str"
            )

        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            return (
                self._is_string_expression(node.left)
                and self._is_string_expression(node.right)
            )

        return False

    def _update_string_variables(self, targets, value):
        is_string = self._is_string_expression(value)

        for target in targets:
            if isinstance(target, ast.Name):
                if is_string:
                    self.string_variables.add(target.id)
                else:
                    self.string_variables.discard(target.id)

    def visit_Assign(self, node):
        self._update_string_variables(node.targets, node.value)
        self.generic_visit(node)

    def visit_AnnAssign(self, node):
        if node.value is not None:
            self._update_string_variables(
                [node.target],
                node.value,
            )

        self.generic_visit(node)

    # --------------------------------------------------
    # IMPORTS
    # --------------------------------------------------

    def visit_Import(self, node):
        for alias in node.names:
            self.imports.append(alias.name)

    def visit_ImportFrom(self, node):
        self.imports.append(node.module or "")

    # --------------------------------------------------
    # LOOPS
    # --------------------------------------------------

    def visit_For(self, node):
        self._visit_loop(node, is_while=False)

    def visit_AsyncFor(self, node):
        self._visit_loop(node, is_while=False)

    def visit_While(self, node):
        self._visit_loop(node, is_while=True)

    def _visit_loop(self, node, is_while):
        self.loop_depth += 1

        if is_while:
            self.while_depth += 1

        self.max_loop_depth = max(
            self.max_loop_depth,
            self.loop_depth,
        )

        if self.current_function:
            name = self.current_function

            self.function_loop_depth[name] = max(
                self.function_loop_depth[name],
                self.loop_depth,
            )

            if is_while:
                self.function_while_loop[name] = True

        self.loop_call_stack.append({})

        self.generic_visit(node)

        self.loop_call_stack.pop()

        if is_while:
            self.while_depth -= 1

        self.loop_depth -= 1

    # --------------------------------------------------
    # FUNCTION CALLS AND COLLECTION OPERATIONS
    # --------------------------------------------------

    def visit_Call(self, node):
        function_name = None

        if isinstance(node.func, ast.Name):
            function_name = node.func.id

        elif isinstance(node.func, ast.Attribute):
            function_name = node.func.attr

        # Detect collections that may grow inside loops.
        if (
            self.current_function
            and self.loop_depth > 0
            and function_name in {
                "append",
                "extend",
                "add",
                "update",
            }
        ):
            self.function_space_growth[
                self.current_function
            ] = True

            self.add_finding(
                "memory",
                "low",
                "A collection may grow inside a loop through "
                f"{function_name}(). Additional memory may "
                "increase with input size.",
                node.lineno,
            )

        # Detect sorting inside loops.
        if (
            self.loop_depth > 0
            and function_name in {"sort", "sorted"}
        ):
            self.add_finding(
                "performance",
                "medium",
                "Sorting inside a loop may repeat expensive work. "
                "Check whether sorting can be moved outside the loop.",
                node.lineno,
            )

        # Detect repeated identical function calls in the same loop.
        if self.loop_call_stack:
            call_signature = ast.dump(
                node,
                include_attributes=False,
            )

            current_loop_calls = self.loop_call_stack[-1]

            current_loop_calls[call_signature] = (
                current_loop_calls.get(call_signature, 0) + 1
            )

            if current_loop_calls[call_signature] == 2:
                self.add_finding(
                    "performance",
                    "low",
                    "The same function call expression appears "
                    "multiple times in this loop. Check whether "
                    "its result can be calculated once and reused.",
                    node.lineno,
                )

        self.generic_visit(node)

    # --------------------------------------------------
    # MEMBERSHIP OPERATIONS
    # --------------------------------------------------

    def visit_Compare(self, node):
        if self.loop_depth > 0:
            for operator in node.ops:
                if isinstance(operator, (ast.In, ast.NotIn)):
                    self.add_finding(
                        "performance",
                        "medium",
                        "Membership testing inside a loop may be "
                        "expensive when the container is a list. "
                        "Consider a set or dictionary when appropriate.",
                        node.lineno,
                    )
                    break

        self.generic_visit(node)

    # --------------------------------------------------
    # AUGMENTED ASSIGNMENT
    # --------------------------------------------------

    def visit_AugAssign(self, node):
        if (
            self.loop_depth > 0
            and isinstance(node.op, ast.Add)
            and isinstance(node.target, ast.Name)
            and (
                node.target.id in self.string_variables
                or self._is_string_expression(node.value)
            )
        ):
            self.add_finding(
                "performance",
                "low",
                "Repeated string concatenation using += inside "
                "a loop may create unnecessary copying. Consider "
                "collecting parts and using ''.join(parts).",
                node.lineno,
            )

        self.generic_visit(node)

    # --------------------------------------------------
    # COMPREHENSIONS AND SPACE COMPLEXITY
    # --------------------------------------------------

    def _visit_comprehension(self, node):
        if self.current_function:
            self.function_comprehension[
                self.current_function
            ] = True

        self.generic_visit(node)

    def visit_ListComp(self, node):
        self._visit_comprehension(node)

    def visit_SetComp(self, node):
        self._visit_comprehension(node)

    def visit_DictComp(self, node):
        self._visit_comprehension(node)

    def visit_GeneratorExp(self, node):
        self.generic_visit(node)

    # --------------------------------------------------
    # COMPLEXITY ESTIMATION
    # --------------------------------------------------

    def analyze_complexity(self):
        for name, info in self.function_complexity.items():
            depth = self.function_loop_depth[name]
            has_while = self.function_while_loop[name]

            if has_while:
                time_complexity = (
                    "O(?) estimated; while-loop termination "
                    "and iteration count are unknown"
                )

            elif depth == 0:
                time_complexity = "O(1) estimated"

            elif depth == 1:
                time_complexity = "O(n) estimated"

            else:
                time_complexity = (
                    f"O(n^{depth}) estimated"
                )

            info["time"] = time_complexity
            info["loop_depth"] = depth

            if self.function_space_growth[name]:
                info["space"] = (
                    "O(n) possible additional space "
                    "(collection growth inside loop detected)"
                )

            elif self.function_comprehension[name]:
                info["space"] = (
                    "O(n) possible additional space "
                    "(container comprehension detected)"
                )

        if any(self.function_space_growth.values()):
            overall_space = (
                "O(n) possible additional space "
                "(collection growth inside loop detected)"
            )

        elif any(self.function_comprehension.values()):
            overall_space = (
                "O(n) possible additional space "
                "(container comprehension detected)"
            )

        else:
            overall_space = (
                "O(1) estimated auxiliary space; "
                "no collection growth or container "
                "comprehension was detected"
            )

        return {
            "functions": self.function_complexity,
            "overall_space": overall_space,
            "maximum_nested_loop_depth": self.max_loop_depth,
            "method": (
                "AST-based heuristic, not a formal proof. "
                "Loop bounds, data sizes, recursion, and "
                "called-function complexity are not fully known."
            ),
        }


# ------------------------------------------------------
# PUBLIC ANALYZER FUNCTION
# ------------------------------------------------------

def analyze_python_code(source_code):
    """
    Analyze Python source code and return structured results.
    Does not execute the supplied code.
    """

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

    analyzer = PythonAnalyzer()
    analyzer.visit(tree)

    complexity = analyzer.analyze_complexity()

    return {
        "status": "success",
        "language": "python",
        "summary": {
            "total_lines": len(source_code.splitlines()),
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
        "complexity": complexity,
        "findings": analyzer.findings,
        "limitations": [
            "Complexity estimates are heuristic, not formal proofs.",
            "Runtime execution time and memory are not measured.",
            "Loop bounds and input sizes are not known.",
            "Recursive and called-function complexity is not fully analyzed.",
            "Collection growth detection is heuristic.",
            "Membership container types are not inferred reliably.",
            "Performance findings require contextual validation.",
            "String detection is conservative and does not perform full type inference.",
        ],
    }
