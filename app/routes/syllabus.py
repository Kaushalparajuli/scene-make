
from flask import Blueprint, render_template, redirect, url_for, request, flash, jsonify
from flask_login import login_required, current_user
from ..models import Syllabus
from .. import db
from ..forms import SyllabusForm

syllabus_bp = Blueprint('syllabus_bp', __name__)

@syllabus_bp.route('/syllabus')
@login_required
def syllabus():
    syllabus = Syllabus.query.filter(Syllabus.parent_id == None).all()
    return render_template('syllabus.html', syllabus=syllabus, user=current_user)

@syllabus_bp.route('/add_syllabus', methods=['GET', 'POST'])
@login_required
def add_syllabus():
    form = SyllabusForm()
    parent_id = request.args.get('parent_id')
    if form.validate_on_submit():
        parent_id = form.parent_id.data
        if not parent_id:
            parent_id = None
        new_syllabus = Syllabus(name=form.name.data, description=form.description.data, parent_id=parent_id)
        db.session.add(new_syllabus)
        db.session.commit()
        return redirect(url_for('syllabus_bp.syllabus'))
    if parent_id:
        form.parent_id.data = parent_id
    return render_template('syllabus_form.html', form=form, title='Add Syllabus', user=current_user)

@syllabus_bp.route('/edit_syllabus/<int:syllabus_id>', methods=['GET', 'POST'])
@login_required
def edit_syllabus(syllabus_id):
    syllabus = Syllabus.query.get_or_404(syllabus_id)
    form = SyllabusForm(obj=syllabus)
    if form.validate_on_submit():
        syllabus.name = form.name.data
        syllabus.description = form.description.data
        parent_id = form.parent_id.data
        if not parent_id:
            parent_id = None
        syllabus.parent_id = parent_id
        db.session.commit()
        return redirect(url_for('syllabus_bp.syllabus'))
    return render_template('syllabus_form.html', form=form, title='Edit Syllabus', user=current_user)

@syllabus_bp.route('/delete_syllabus/<int:syllabus_id>', methods=['POST'])
@login_required
def delete_syllabus(syllabus_id):
    syllabus = Syllabus.query.get_or_404(syllabus_id)
    db.session.delete(syllabus)
    db.session.commit()
    return redirect(url_for('syllabus_bp.syllabus'))

@syllabus_bp.route('/api/syllabus/<int:parent_id>')
@login_required
def get_syllabus_children(parent_id):
    children = Syllabus.query.filter_by(parent_id=parent_id).all()
    return jsonify([{'id': child.id, 'name': child.name} for child in children])
