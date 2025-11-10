from flask_login import UserMixin
from . import db

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(100), unique=True, nullable=False)
    password = db.Column(db.String(256), nullable=False)

class Syllabus(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text)
    parent_id = db.Column(db.Integer, db.ForeignKey('syllabus.id'))
    parent = db.relationship('Syllabus', remote_side=[id], backref='children')

class Script(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(255), nullable=False)
    description = db.Column(db.Text)
    syllabus_id = db.Column(db.Integer, db.ForeignKey('syllabus.id'))
    syllabus = db.relationship('Syllabus', backref='scripts')
    scenes = db.relationship('Scene', backref='script', lazy=True, cascade="all, delete-orphan")

class Scene(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(255), nullable=False)
    description = db.Column(db.Text, nullable=False)
    code = db.Column(db.Text)
    video_path = db.Column(db.String(255))
    script_id = db.Column(db.Integer, db.ForeignKey('script.id'), nullable=False)
