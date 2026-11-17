
import os
import django

# Initialize Django before importing the AI model
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()

from ai_engine.inference import generate_answer


message = """
Analyze the supplied Python code.

Identify:
1. What the code does.
2. Any actual bugs or potential edge cases.
3. Time complexity, defining n.
4. Auxiliary space complexity.
5. Whether an optimization is necessary.

Only discuss the supplied Python code. Do not invent errors or recommend unrelated technologies.
"""

code = """
def calculate_total(numbers):
    total = 0
    for number in numbers:
        total += number
    return total

def calculate_average(numbers):
    total = calculate_total(numbers)
    return total / len(numbers)

numbers = [10, 20, 30, 40]
print(calculate_average(numbers))
"""

print("\nRunning StudentCode AI evaluation...")
print("=" * 60)

answer = generate_answer(message, code)

print("\nMODEL ANSWER")
print("=" * 60)
print(answer)

with open("evaluation_test_01.txt", "w", encoding="utf-8") as file:
    file.write(answer)

print("\nSaved: evaluation_test_01.txt")
