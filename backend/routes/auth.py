import os
import sys

# Ensure backend root is in sys.path for direct imports
backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from flask import Blueprint, request, jsonify
from flask_jwt_extended import create_access_token, jwt_required, get_jwt_identity
from werkzeug.security import generate_password_hash, check_password_hash

from database import db
from models import Employee, Department

auth_bp = Blueprint('auth', __name__, url_prefix='/api/auth')

@auth_bp.route('/register', methods=['POST'])
def register():
    if not request.is_json:
        return jsonify({"message": "Missing JSON in request"}), 400

    data = request.get_json()
    if not data:
        return jsonify({"message": "Missing JSON in request"}), 400

    email = (data.get('email') or '').strip().lower()
    password = data.get('password') or ''
    confirm_password = data.get('confirm_password') or ''
    role = (data.get('role') or 'Employee').strip()
    name = (data.get('name') or '').strip()

    if not email or not password:
        return jsonify({"message": "Email and password are required"}), 400

    if confirm_password and password != confirm_password:
        return jsonify({"message": "Passwords do not match"}), 400

    if len(password) < 6:
        return jsonify({"message": "Password must be at least 6 characters long"}), 400

    if role not in ['Admin', 'Employee']:
        return jsonify({"message": "Role must be either 'Admin' or 'Employee'"}), 400

    # Check if user already exists
    existing = Employee.query.filter_by(email=email).first()
    if existing:
        return jsonify({"message": "An account with this email already exists"}), 409

    # Generate name from email if not provided
    if not name:
        name = email.split('@')[0].replace('.', ' ').replace('_', ' ').replace('-', ' ').title()

    # Assign default department if available
    default_dept = Department.query.first()
    dept_id = default_dept.id if default_dept else None

    # Create new Employee
    new_employee = Employee(
        name=name,
        email=email,
        password_hash=generate_password_hash(password),
        role=role,
        department_id=dept_id,
        points=100 if role == 'Admin' else 50,
        xp=250 if role == 'Admin' else 100
    )

    db.session.add(new_employee)
    db.session.commit()

    # Inject additional claims for roles and departments
    additional_claims = {
        "role": new_employee.role,
        "name": new_employee.name,
        "department": new_employee.department.name if new_employee.department else None
    }
    access_token = create_access_token(identity=new_employee.email, additional_claims=additional_claims)

    return jsonify({
        "message": "Account created successfully",
        "token": access_token,
        "user": new_employee.to_dict()
    }), 201

@auth_bp.route('/login', methods=['POST'])
def login():
    if not request.is_json:
        return jsonify({"message": "Missing JSON in request"}), 400

    data = request.get_json()
    if not data:
        return jsonify({"message": "Missing JSON in request"}), 400

    email = data.get('email', None)
    password = data.get('password', None)

    if not email or not password:
        return jsonify({"message": "Missing email or password"}), 400

    # Query the real SQLite database for the employee
    employee = Employee.query.filter_by(email=email).first()
    if not employee or not check_password_hash(employee.password_hash, password):
        return jsonify({"message": "Bad email or password"}), 401

    # Inject additional claims for roles and departments
    additional_claims = {
        "role": employee.role,
        "name": employee.name,
        "department": employee.department.name if employee.department else None
    }
    access_token = create_access_token(identity=employee.email, additional_claims=additional_claims)
    
    return jsonify({
        "token": access_token,
        "user": employee.to_dict()
    }), 200

@auth_bp.route('/me', methods=['GET'])
@jwt_required()
def me():
    current_user_email = get_jwt_identity()
    employee = Employee.query.filter_by(email=current_user_email).first()
    if not employee:
        return jsonify({"message": "User not found"}), 404
        
    return jsonify({
        "user": employee.to_dict()
    }), 200

@auth_bp.route('/logout', methods=['POST'])
def logout():
    # Stateless token clearing is handled on client side
    return jsonify({"message": "Successfully logged out"}), 200
