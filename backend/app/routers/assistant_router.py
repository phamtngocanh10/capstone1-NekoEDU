"""Teaching Assistant API used by the existing React screens."""
from flask import jsonify, request
from flask_jwt_extended import current_user
from flask_smorest import Blueprint

from app.middlewares.auth import auth_required
from app.models import RoleCode
from app.routers.lecturer_router import payload, transactional
from app.services import assistant_service as service

router = Blueprint("assistant_workflows", __name__, description="Lớp, điểm danh và bản nháp của trợ giảng")


@router.route("/workspace", methods=["GET"])
@auth_required(RoleCode.TEACHING_ASSISTANT)
@transactional
def workspace():
    return jsonify(service.workspace(current_user))


@router.route("/sessions", methods=["GET"])
@auth_required(RoleCode.TEACHING_ASSISTANT)
@transactional
def sessions():
    return jsonify(service.sessions(current_user, request.args.get("date"), request.args.get("end")))


@router.route("/classes/<int:cid>/students", methods=["GET"])
@auth_required(RoleCode.TEACHING_ASSISTANT)
@transactional
def students(cid):
    return jsonify(service.students(current_user, cid))


@router.route("/attendance-session", methods=["GET"])
@auth_required(RoleCode.TEACHING_ASSISTANT)
@transactional
def attendance_session():
    return jsonify(service.attendance_session(current_user, request.args.get("sessionId"), request.args.get("classId"), request.args.get("date")))


@router.route("/sessions/<int:sid>/attendance", methods=["GET", "PUT"])
@auth_required(RoleCode.TEACHING_ASSISTANT)
@transactional
def attendance(sid):
    return jsonify(service.save_attendance(current_user, sid, payload()) if request.method == "PUT" else service.attendance(current_user, sid))


@router.route("/grading-requests", methods=["POST"])
@auth_required(RoleCode.TEACHING_ASSISTANT)
@transactional
def create_request():
    return jsonify(service.create_request(current_user, payload())), 201


@router.route("/grants/<int:gid>/draft", methods=["GET", "PUT"])
@auth_required(RoleCode.TEACHING_ASSISTANT)
@transactional
def draft(gid):
    return jsonify(service.save_draft(current_user, gid, payload()) if request.method == "PUT" else service.grade_draft(current_user, gid))


@router.route("/grants/<int:gid>/submissions", methods=["POST"])
@auth_required(RoleCode.TEACHING_ASSISTANT)
@transactional
def submit(gid):
    return jsonify(service.submit_grades(current_user, gid, payload())), 201
