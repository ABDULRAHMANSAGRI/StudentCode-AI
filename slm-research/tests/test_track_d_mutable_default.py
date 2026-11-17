
def add_tag_bad(tag, tags=[]):
    tags.append(tag)
    return tags


def add_tag_fixed(tag, tags=None):
    if tags is None:
        tags = []
    tags.append(tag)
    return tags


def test_original_function_reproduces_bug():
    first = add_tag_bad("python")
    second = add_tag_bad("django")

    assert first == ["python", "django"]
    assert second == ["python", "django"]


def test_fixed_function_creates_independent_lists():
    first = add_tag_fixed("python")
    second = add_tag_fixed("django")

    assert first == ["python"]
    assert second == ["django"]


def test_fixed_function_accepts_existing_list():
    existing = ["java"]
    result = add_tag_fixed("python", existing)

    assert result == ["java", "python"]
    assert result is existing
