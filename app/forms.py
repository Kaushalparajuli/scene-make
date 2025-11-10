from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField, BooleanField, SubmitField, TextAreaField, SelectField
from wtforms.validators import DataRequired, Optional

class UserForm(FlaskForm):
    username = StringField('Username', validators=[DataRequired()])
    password = PasswordField('Password', validators=[DataRequired()])
    submit = SubmitField('Submit')

class SyllabusForm(FlaskForm):
    name = StringField('Name', validators=[DataRequired()])
    description = TextAreaField('Description')
    parent_id = StringField('Parent ID')
    submit = SubmitField('Submit')

class ScriptForm(FlaskForm):
    subject = SelectField('Subject', coerce=int, validators=[DataRequired()])
    unit = SelectField('Unit', coerce=int, validators=[Optional()])
    chapter = SelectField('Chapter', coerce=int, validators=[Optional()])
    submit = SubmitField('Submit')
