class Quiz:
    def __init__(self, id, course_id, title, created_at):
        self.id = id
        self.course_id = course_id
        self.title = title
        self.created_at = created_at

    @staticmethod
    def from_db_row(row):
        if row is None:
            return None
        return Quiz(
            id=row['id'],
            course_id=row['course_id'],
            title=row['title'],
            created_at=row['created_at']
        )


class QuizQuestion:
    def __init__(self, id, quiz_id, question_text, option_a, option_b,
                 option_c, option_d, correct_answer, explanation):
        self.id = id
        self.quiz_id = quiz_id
        self.question_text = question_text
        self.option_a = option_a
        self.option_b = option_b
        self.option_c = option_c
        self.option_d = option_d
        self.correct_answer = correct_answer
        self.explanation = explanation

    @staticmethod
    def from_db_row(row):
        if row is None:
            return None
        return QuizQuestion(
            id=row['id'],
            quiz_id=row['quiz_id'],
            question_text=row['question_text'],
            option_a=row['option_a'],
            option_b=row['option_b'],
            option_c=row['option_c'],
            option_d=row['option_d'],
            correct_answer=row['correct_answer'],
            explanation=row.get('explanation')
        )
