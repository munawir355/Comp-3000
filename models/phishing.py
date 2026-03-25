class PhishingTest:
    def __init__(self, id, user_id, email_sender, email_subject, email_body,
                 is_phishing_actual, user_prediction, model_confidence, tested_at):
        self.id = id
        self.user_id = user_id
        self.email_sender = email_sender
        self.email_subject = email_subject
        self.email_body = email_body
        self.is_phishing_actual = is_phishing_actual
        self.user_prediction = user_prediction
        self.model_confidence = model_confidence
        self.tested_at = tested_at

    @property
    def user_correct(self):
        return self.is_phishing_actual == self.user_prediction

    @staticmethod
    def from_db_row(row):
        if row is None:
            return None
        return PhishingTest(
            id=row['id'],
            user_id=row['user_id'],
            email_sender=row.get('email_sender'),
            email_subject=row.get('email_subject'),
            email_body=row.get('email_body'),
            is_phishing_actual=row.get('is_phishing_actual'),
            user_prediction=row.get('user_prediction'),
            model_confidence=row.get('model_confidence'),
            tested_at=row.get('tested_at')
        )
