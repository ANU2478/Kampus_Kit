"""Library catalogue, e-book access, circulation and delegated librarian access."""
from datetime import date, datetime, timedelta
from pathlib import Path
import secrets

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from passlib.context import CryptContext
from pydantic import BaseModel, Field
from sqlalchemy import Boolean, Column, Date, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Session

from backend.database.database import Base, engine, get_db
from backend.directory_lifecycle_routes import is_account_active, verify_admin_credentials
from backend.models.faculty import Faculty
from backend.models.student import Student

router = APIRouter(prefix="/library", tags=["Library"])
UPLOAD_DIR = Path(__file__).resolve().parent / "uploads" / "library"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
MAX_BOOK_FILE_BYTES = 40 * 1024 * 1024
_passwords = CryptContext(schemes=["bcrypt"], deprecated="auto")


class LibraryManager(Base):
    __tablename__ = "library_managers"
    id = Column(Integer, primary_key=True, index=True)
    faculty_id = Column(Integer, ForeignKey("faculty.id"), nullable=False, unique=True, index=True)
    is_active = Column(Boolean, nullable=False, default=True)
    granted_by_admin_id = Column(Integer, nullable=False)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)


class LibraryBook(Base):
    __tablename__ = "library_books"
    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(240), nullable=False, index=True)
    author = Column(String(200), nullable=False, default="")
    isbn = Column(String(40), nullable=True, index=True)
    publisher = Column(String(200), nullable=True, default="")
    category = Column(String(120), nullable=True, default="")
    description = Column(Text, nullable=True, default="")
    total_copies = Column(Integer, nullable=False, default=0)
    available_copies = Column(Integer, nullable=False, default=0)
    ebook_path = Column(String(500), nullable=True)
    is_active = Column(Boolean, nullable=False, default=True, index=True)
    added_by_role = Column(String(20), nullable=False)
    added_by_id = Column(Integer, nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow, index=True)


class LibraryUpdate(Base):
    __tablename__ = "library_updates"
    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(200), nullable=False)
    message = Column(Text, nullable=False)
    kind = Column(String(40), nullable=False, default="announcement")
    book_id = Column(Integer, ForeignKey("library_books.id"), nullable=True)
    is_active = Column(Boolean, nullable=False, default=True, index=True)
    created_by_role = Column(String(20), nullable=False)
    created_by_id = Column(Integer, nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow, index=True)


class LibraryLoan(Base):
    __tablename__ = "library_loans"
    id = Column(Integer, primary_key=True, index=True)
    book_id = Column(Integer, ForeignKey("library_books.id"), nullable=False, index=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False, index=True)
    status = Column(String(20), nullable=False, default="requested", index=True)
    requested_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    issued_at = Column(DateTime, nullable=True)
    due_date = Column(Date, nullable=True)
    returned_at = Column(DateTime, nullable=True)
    handled_by_faculty_id = Column(Integer, nullable=True)


Base.metadata.create_all(bind=engine)


class AdminCredentials(BaseModel):
    admin_email: str = Field(min_length=3, max_length=255)
    admin_password: str = Field(min_length=1, max_length=200)


class StaffActor(BaseModel):
    actor_role: str
    actor_id: int
    actor_email: str
    actor_password: str = Field(min_length=1, max_length=200)


class AssignLibrarian(AdminCredentials):
    faculty_id: int
    is_active: bool = True


class StudentBookRequest(BaseModel):
    student_id: int
    book_id: int


class LoanAction(StaffActor):
    action: str
    due_date: date | None = None


class UpdateCreate(StaffActor):
    title: str = Field(min_length=2, max_length=200)
    message: str = Field(min_length=2, max_length=4000)


def _verify_staff(db: Session, role: str, user_id: int, email: str, password: str):
    if role == "Admin":
        admin = verify_admin_credentials(db, email, password)
        if user_id and user_id != admin.id:
            raise HTTPException(status_code=403, detail="Admin identity does not match the verified account.")
        return admin
    if role != "Faculty":
        raise HTTPException(status_code=400, detail="Only Admin or an assigned librarian can manage the library.")
    faculty = db.query(Faculty).filter(Faculty.id == user_id, Faculty.email.ilike(email.strip())).first()
    manager = db.query(LibraryManager).filter(LibraryManager.faculty_id == user_id, LibraryManager.is_active.is_(True)).first()
    if not faculty or not manager or not is_account_active(db, "Faculty", user_id):
        raise HTTPException(status_code=403, detail="This teacher is not an active Library Manager. Ask Admin to assign library authority.")
    stored = faculty.password_hash or ""
    try:
        valid = _passwords.verify(password, stored) if stored.startswith(("$2a$", "$2b$", "$2y$")) else secrets.compare_digest(str(stored), str(password))
    except Exception:
        valid = False
    if not valid:
        raise HTTPException(status_code=401, detail="Teacher verification failed.")
    return faculty


def _book_payload(book: LibraryBook):
    return {"id": book.id, "title": book.title, "author": book.author, "isbn": book.isbn or "", "publisher": book.publisher or "", "category": book.category or "", "description": book.description or "", "total_copies": book.total_copies, "available_copies": book.available_copies, "hard_copy_available": book.available_copies > 0, "has_ebook": bool(book.ebook_path), "ebook_path": book.ebook_path, "added_by_role": book.added_by_role, "created_at": book.created_at.isoformat() if book.created_at else None}


def _loan_payload(db: Session, loan: LibraryLoan):
    book = db.query(LibraryBook).filter(LibraryBook.id == loan.book_id).first()
    return {"id": loan.id, "book_id": loan.book_id, "book_title": book.title if book else "Removed book", "author": book.author if book else "", "status": loan.status, "requested_at": loan.requested_at.isoformat() if loan.requested_at else None, "issued_at": loan.issued_at.isoformat() if loan.issued_at else None, "due_date": loan.due_date.isoformat() if loan.due_date else None, "returned_at": loan.returned_at.isoformat() if loan.returned_at else None}


@router.get("/books")
def search_books(search: str = "", category: str = "", db: Session = Depends(get_db)):
    query = db.query(LibraryBook).filter(LibraryBook.is_active.is_(True))
    if search.strip():
        term = f"%{search.strip()}%"
        query = query.filter((LibraryBook.title.ilike(term)) | (LibraryBook.author.ilike(term)) | (LibraryBook.isbn.ilike(term)))
    if category.strip():
        query = query.filter(LibraryBook.category.ilike(f"%{category.strip()}%"))
    books = query.order_by(LibraryBook.title.asc()).limit(200).all()
    return {"success": True, "books": [_book_payload(book) for book in books]}


@router.get("/updates")
def library_updates(db: Session = Depends(get_db)):
    rows = db.query(LibraryUpdate).filter(LibraryUpdate.is_active.is_(True)).order_by(LibraryUpdate.created_at.desc()).limit(50).all()
    return {"success": True, "updates": [{"id": row.id, "title": row.title, "message": row.message, "kind": row.kind, "created_at": row.created_at.isoformat()} for row in rows]}


@router.get("/students/{student_id}/loans")
def student_loans(student_id: int, db: Session = Depends(get_db)):
    student = db.query(Student).filter(Student.id == student_id).first()
    if not student or not is_account_active(db, "Student", student_id):
        raise HTTPException(status_code=404, detail="Active student not found.")
    rows = db.query(LibraryLoan).filter(LibraryLoan.student_id == student_id).order_by(LibraryLoan.requested_at.desc()).all()
    return {"success": True, "loans": [_loan_payload(db, row) for row in rows]}


@router.post("/loans/request")
def request_book(data: StudentBookRequest, db: Session = Depends(get_db)):
    student = db.query(Student).filter(Student.id == data.student_id).first()
    if not student or not is_account_active(db, "Student", data.student_id):
        raise HTTPException(status_code=404, detail="Active student not found.")
    book = db.query(LibraryBook).filter(LibraryBook.is_active.is_(True), LibraryBook.id == data.book_id).first()
    if not book:
        raise HTTPException(status_code=400, detail="Select a valid book.")
    if book.available_copies < 1:
        raise HTTPException(status_code=409, detail="No hard copies are currently available.")
    existing = db.query(LibraryLoan).filter(LibraryLoan.student_id == student.id, LibraryLoan.book_id == book.id, LibraryLoan.status.in_(["requested", "issued"])).first()
    if existing:
        raise HTTPException(status_code=409, detail="You already have an active request or loan for this book.")
    row = LibraryLoan(book_id=book.id, student_id=student.id)
    db.add(row); db.flush()
    from backend.engagement import _add_notif
    request_title = f"Library request: {book.title}"
    request_body = f"{student.name} ({student.roll_number or 'student'}) requested a hard copy."
    _add_notif(db, "Admin", None, "library", "normal", request_title, request_body, "library_loan", row.id)
    for manager in db.query(LibraryManager).filter(LibraryManager.is_active.is_(True)).all():
        if is_account_active(db, "Faculty", manager.faculty_id):
            _add_notif(db, "Faculty", manager.faculty_id, "library", "normal", request_title, request_body, "library_loan", row.id)
    db.commit(); db.refresh(row)
    return {"success": True, "message": "Book request sent to the library.", "loan": _loan_payload(db, row)}


@router.post("/loans/{loan_id}/action")
def manage_loan(loan_id: int, data: LoanAction, db: Session = Depends(get_db)):
    actor = _verify_staff(db, data.actor_role, data.actor_id, data.actor_email, data.actor_password)
    loan = db.query(LibraryLoan).filter(LibraryLoan.id == loan_id).first()
    if not loan:
        raise HTTPException(status_code=404, detail="Library request not found.")
    if data.action == "issue":
        book = db.query(LibraryBook).filter(LibraryBook.id == loan.book_id, LibraryBook.is_active.is_(True)).first()
        if loan.status != "requested": raise HTTPException(status_code=409, detail="This request is no longer pending.")
        if not book or book.available_copies < 1: raise HTTPException(status_code=409, detail="No hard copies are currently available.")
        loan.status = "issued"; loan.issued_at = datetime.utcnow(); loan.due_date = data.due_date or (date.today() + timedelta(days=14)); book.available_copies -= 1
    elif data.action == "reject":
        if loan.status != "requested": raise HTTPException(status_code=409, detail="Only pending requests can be rejected.")
        loan.status = "rejected"
    elif data.action == "return":
        if loan.status != "issued": raise HTTPException(status_code=409, detail="Only issued books can be marked returned.")
        loan.status = "returned"; loan.returned_at = datetime.utcnow()
        book = db.query(LibraryBook).filter(LibraryBook.id == loan.book_id).first()
        if book: book.available_copies = min(book.total_copies, book.available_copies + 1)
    else:
        raise HTTPException(status_code=400, detail="Action must be issue, reject, or return.")
    loan.handled_by_faculty_id = actor.id if data.actor_role == "Faculty" else None
    from backend.engagement import _add_notif
    book = db.query(LibraryBook).filter(LibraryBook.id == loan.book_id).first()
    title = book.title if book else "your requested book"
    if data.action == "issue":
        body = f"Your request for {title} was approved. Please return it by {loan.due_date}."
    elif data.action == "reject":
        body = f"Your request for {title} was declined by the library."
    else:
        body = f"Your return of {title} has been recorded. Thank you."
    _add_notif(db, "Student", loan.student_id, "library", "normal", "Library request updated", body, "library_loan", loan.id)
    db.commit()
    return {"success": True, "message": "Library request updated.", "loan": _loan_payload(db, loan)}


@router.post("/staff/loans")
def staff_loans(data: StaffActor, status: str = "", db: Session = Depends(get_db)):
    _verify_staff(db, data.actor_role, data.actor_id, data.actor_email, data.actor_password)
    query = db.query(LibraryLoan)
    if status.strip(): query = query.filter(LibraryLoan.status == status.strip())
    rows = query.order_by(LibraryLoan.requested_at.desc()).limit(300).all()
    result = []
    for row in rows:
        item = _loan_payload(db, row); student = db.query(Student).filter(Student.id == row.student_id).first()
        item.update({"student_id": row.student_id, "student_name": student.name if student else "", "roll_number": student.roll_number if student else ""}); result.append(item)
    return {"success": True, "loans": result}


@router.post("/staff/books")
def staff_books(data: StaffActor, db: Session = Depends(get_db)):
    _verify_staff(db, data.actor_role, data.actor_id, data.actor_email, data.actor_password)
    return {"success": True, "books": [_book_payload(book) for book in db.query(LibraryBook).filter(LibraryBook.is_active.is_(True)).order_by(LibraryBook.created_at.desc()).all()]}


@router.patch("/books/{book_id}")
async def update_book(book_id: int, actor_role: str = Form(...), actor_id: int = Form(...), actor_email: str = Form(...), actor_password: str = Form(...), title: str = Form(...), author: str = Form(""), isbn: str = Form(""), publisher: str = Form(""), category: str = Form(""), description: str = Form(""), total_copies: int = Form(...), ebook: UploadFile | None = File(None), remove_ebook: bool = Form(False), db: Session = Depends(get_db)):
    actor = _verify_staff(db, actor_role, actor_id, actor_email, actor_password)
    book = db.query(LibraryBook).filter(LibraryBook.id == book_id, LibraryBook.is_active.is_(True)).first()
    if not book:
        raise HTTPException(status_code=404, detail="Active catalogue book not found.")
    if not title.strip():
        raise HTTPException(status_code=400, detail="Book title is required.")
    if total_copies < 0:
        raise HTTPException(status_code=400, detail="Copy count cannot be negative.")
    issued_count = db.query(LibraryLoan).filter(LibraryLoan.book_id == book.id, LibraryLoan.status == "issued").count()
    if total_copies < issued_count:
        raise HTTPException(status_code=409, detail=f"There are {issued_count} issued copy/copies. Total copies cannot be lower than that.")
    new_ebook_path = None
    if ebook and ebook.filename:
        suffix = Path(ebook.filename).suffix.lower()
        if suffix not in {".pdf", ".txt", ".md"}:
            raise HTTPException(status_code=400, detail="E-books must be PDF, TXT or Markdown files.")
        content = await ebook.read(MAX_BOOK_FILE_BYTES + 1)
        if not content:
            raise HTTPException(status_code=400, detail="The e-book file is empty.")
        if len(content) > MAX_BOOK_FILE_BYTES:
            raise HTTPException(status_code=413, detail="E-book exceeds the 40 MB limit.")
        saved = f"{datetime.utcnow():%Y%m%d%H%M%S}_{secrets.token_hex(8)}{suffix}"
        (UPLOAD_DIR / saved).write_bytes(content)
        new_ebook_path = f"uploads/library/{saved}"
    book.title = title.strip()
    book.author = author.strip()
    book.isbn = isbn.strip()
    book.publisher = publisher.strip()
    book.category = category.strip()
    book.description = description.strip()
    book.total_copies = total_copies
    book.available_copies = total_copies - issued_count
    book.added_by_role = actor_role
    book.added_by_id = actor.id
    if new_ebook_path:
        book.ebook_path = new_ebook_path
    elif remove_ebook:
        book.ebook_path = None
    db.commit()
    db.refresh(book)
    return {"success": True, "message": "Book details and inventory updated.", "book": _book_payload(book)}


@router.post("/books", status_code=201)
async def add_book(actor_role: str = Form(...), actor_id: int = Form(...), actor_email: str = Form(...), actor_password: str = Form(...), title: str = Form(...), author: str = Form(""), isbn: str = Form(""), publisher: str = Form(""), category: str = Form(""), description: str = Form(""), total_copies: int = Form(0), ebook: UploadFile | None = File(None), db: Session = Depends(get_db)):
    actor = _verify_staff(db, actor_role, actor_id, actor_email, actor_password)
    if not title.strip(): raise HTTPException(status_code=400, detail="Book title is required.")
    if total_copies < 0: raise HTTPException(status_code=400, detail="Copy count cannot be negative.")
    ebook_path = None
    if ebook and ebook.filename:
        suffix = Path(ebook.filename).suffix.lower()
        if suffix not in {".pdf", ".txt", ".md"}: raise HTTPException(status_code=400, detail="E-books must be PDF, TXT or Markdown files.")
        content = await ebook.read(MAX_BOOK_FILE_BYTES + 1)
        if not content: raise HTTPException(status_code=400, detail="The e-book file is empty.")
        if len(content) > MAX_BOOK_FILE_BYTES: raise HTTPException(status_code=413, detail="E-book exceeds the 40 MB limit.")
        saved = f"{datetime.utcnow():%Y%m%d%H%M%S}_{secrets.token_hex(8)}{suffix}"
        (UPLOAD_DIR / saved).write_bytes(content); ebook_path = f"uploads/library/{saved}"
    row = LibraryBook(title=title.strip(), author=author.strip(), isbn=isbn.strip(), publisher=publisher.strip(), category=category.strip(), description=description.strip(), total_copies=total_copies, available_copies=total_copies, ebook_path=ebook_path, added_by_role=actor_role, added_by_id=actor.id)
    db.add(row); db.flush()
    db.add(LibraryUpdate(title=f"New arrival: {row.title}", message=f"{row.title} by {row.author or 'Unknown author'} has been added to the library catalogue.", kind="new_arrival", book_id=row.id, created_by_role=actor_role, created_by_id=actor.id))
    from backend.engagement import _add_notif
    _add_notif(db, "Student", None, "library", "normal", f"New library arrival: {row.title}", f"{row.title} by {row.author or 'Unknown author'} is now listed in the library catalogue.", "library_book", row.id)
    db.commit(); db.refresh(row)
    return {"success": True, "message": "Book added to the library.", "book": _book_payload(row)}


@router.delete("/books/{book_id}")
def remove_book(book_id: int, data: StaffActor, db: Session = Depends(get_db)):
    _verify_staff(db, data.actor_role, data.actor_id, data.actor_email, data.actor_password)
    book = db.query(LibraryBook).filter(LibraryBook.id == book_id).first()
    if not book: raise HTTPException(status_code=404, detail="Book not found.")
    if db.query(LibraryLoan).filter(LibraryLoan.book_id == book_id, LibraryLoan.status.in_(["requested", "issued"])).count():
        raise HTTPException(status_code=409, detail="Resolve pending requests and active loans before removing this book.")
    book.is_active = False
    db.query(LibraryUpdate).filter(LibraryUpdate.book_id == book_id).update({"is_active": False})
    db.commit()
    return {"success": True, "message": "Book removed from the active catalogue. Loan history is retained."}


@router.post("/updates")
def create_update(data: UpdateCreate, db: Session = Depends(get_db)):
    actor = _verify_staff(db, data.actor_role, data.actor_id, data.actor_email, data.actor_password)
    row = LibraryUpdate(title=data.title.strip(), message=data.message.strip(), kind="announcement", created_by_role=data.actor_role, created_by_id=actor.id)
    db.add(row); db.commit(); db.refresh(row)
    from backend.engagement import _add_notif
    _add_notif(db, "Student", None, "library", "normal", row.title, row.message, "library_update", row.id)
    db.commit()
    return {"success": True, "message": "Library update published."}


@router.delete("/updates/{update_id}")
def remove_update(update_id: int, data: StaffActor, db: Session = Depends(get_db)):
    _verify_staff(db, data.actor_role, data.actor_id, data.actor_email, data.actor_password)
    row = db.query(LibraryUpdate).filter(LibraryUpdate.id == update_id).first()
    if not row: raise HTTPException(status_code=404, detail="Library update not found.")
    row.is_active = False; db.commit()
    return {"success": True, "message": "Library update removed."}


@router.post("/admin/managers")
def assign_library_manager(data: AssignLibrarian, db: Session = Depends(get_db)):
    admin = verify_admin_credentials(db, data.admin_email, data.admin_password)
    faculty = db.query(Faculty).filter(Faculty.id == data.faculty_id).first()
    if not faculty or not is_account_active(db, "Faculty", faculty.id): raise HTTPException(status_code=404, detail="Active faculty member not found.")
    row = db.query(LibraryManager).filter(LibraryManager.faculty_id == faculty.id).first()
    if row: row.is_active = data.is_active; row.granted_by_admin_id = admin.id; row.updated_at = datetime.utcnow()
    else: row = LibraryManager(faculty_id=faculty.id, is_active=data.is_active, granted_by_admin_id=admin.id); db.add(row)
    db.commit()
    return {"success": True, "message": "Library authority updated."}


@router.post("/admin/managers/list")
def list_library_managers(data: AdminCredentials, db: Session = Depends(get_db)):
    verify_admin_credentials(db, data.admin_email, data.admin_password)
    rows = db.query(LibraryManager).order_by(LibraryManager.updated_at.desc()).all()
    managers = []
    for row in rows:
        faculty = db.query(Faculty).filter(Faculty.id == row.faculty_id).first()
        managers.append({"id": row.id, "faculty_id": row.faculty_id, "name": faculty.name if faculty else "Former faculty", "email": faculty.email if faculty else "", "department": faculty.department if faculty else "", "is_active": row.is_active})
    return {"success": True, "managers": managers}


@router.get("/ebooks/{book_id}")
def read_ebook(book_id: int, download: bool = False, db: Session = Depends(get_db)):
    book = db.query(LibraryBook).filter(LibraryBook.id == book_id, LibraryBook.is_active.is_(True)).first()
    if not book or not book.ebook_path: raise HTTPException(status_code=404, detail="E-book not available.")
    target = (Path(__file__).resolve().parent / book.ebook_path).resolve()
    if UPLOAD_DIR.resolve() not in target.parents or not target.is_file(): raise HTTPException(status_code=404, detail="E-book file not found.")
    disposition = "attachment" if download else "inline"
    return FileResponse(target, headers={"Content-Disposition": f'{disposition}; filename="{target.name}"'})
