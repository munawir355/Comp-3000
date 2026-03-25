class Course:
    def __init__(self, id, title, description, category, content,
                 thumbnail_url, created_by, deadline_days, is_active, created_at):
        self.id = id
        self.title = title
        self.description = description
        self.category = category
        self.content = content
        self.thumbnail_url = thumbnail_url
        self.created_by = created_by
        self.deadline_days = deadline_days
        self.is_active = is_active
        self.created_at = created_at

    @staticmethod
    def from_db_row(row):
        if row is None:
            return None
        return Course(
            id=row['id'],
            title=row['title'],
            description=row.get('description'),
            category=row['category'],
            content=row.get('content'),
            thumbnail_url=row.get('thumbnail_url'),
            created_by=row.get('created_by'),
            deadline_days=row.get('deadline_days', 7),
            is_active=row['is_active'],
            created_at=row['created_at']
        )
