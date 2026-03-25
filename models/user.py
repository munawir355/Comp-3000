from flask_login import UserMixin


class User(UserMixin):
    def __init__(self, id, email, password_hash, first_name, last_name,
                 phone, employee_id, department, role, is_active, created_at, updated_at=None):
        self.id = id
        self.email = email
        self.password_hash = password_hash
        self.first_name = first_name
        self.last_name = last_name
        self.phone = phone
        self.employee_id = employee_id
        self.department = department
        self.role = role
        self._is_active = is_active
        self.created_at = created_at
        self.updated_at = updated_at

    @property
    def is_active(self):
        return bool(self._is_active)

    @property
    def full_name(self):
        return f"{self.first_name} {self.last_name}"

    def is_admin(self):
        return self.role == 'admin'

    @staticmethod
    def from_db_row(row):
        if row is None:
            return None
        return User(
            id=row['id'],
            email=row['email'],
            password_hash=row['password_hash'],
            first_name=row['first_name'],
            last_name=row['last_name'],
            phone=row.get('phone'),
            employee_id=row.get('employee_id'),
            department=row.get('department'),
            role=row['role'],
            is_active=row['is_active'],
            created_at=row['created_at'],
            updated_at=row.get('updated_at')
        )
