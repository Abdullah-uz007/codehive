import json
import sys
quiz, score = json.load(open(sys.argv[1], encoding="utf-8")), 0
answers = sys.stdin.read().splitlines()
for item, answer in zip(quiz, answers):
    print(item["question"])
    if answer.strip().lower() == item["answer"].strip().lower():
        score += 1
        print("Correct")
    else:
        print("Wrong:", item["answer"])
print(f"Score: {score}/{len(quiz)} ({score * 100 // len(quiz)}%)")
