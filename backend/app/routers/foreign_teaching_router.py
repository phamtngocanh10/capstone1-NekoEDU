from flask import request
from flask_jwt_extended import current_user
from flask_smorest import Blueprint
from marshmallow import Schema,fields,validate
from app.middlewares.auth import auth_required
from app.models import RoleCode
from app.services import foreign_teaching_service as service

router=Blueprint('foreign_teaching',__name__,description='Phân công 30 phút giáo viên nước ngoài trong buổi học')

class PlanSchema(Schema):
    effectiveFrom=fields.Date(required=True)

class RuleSchema(Schema):
    staffId=fields.Integer(required=True,validate=validate.Range(min=1))
    scheduleId=fields.Integer(required=True,validate=validate.Range(min=1))
    startTime=fields.String(required=True,validate=validate.Regexp(r'^\d{2}:\d{2}$'))

@router.route('/manager/foreign-teaching',methods=['GET'])
@auth_required(RoleCode.MANAGER)
def catalog():
    return service.catalog(actor=current_user)

@router.route('/manager/foreign-teaching/plans',methods=['POST'])
@auth_required(RoleCode.MANAGER)
@router.arguments(PlanSchema)
def create(payload):
    return service.create(payload,actor=current_user,ip_address=request.remote_addr),201

@router.route('/manager/foreign-teaching/plans/<int:pid>/rules/<int:rid>',methods=['PUT'])
@auth_required(RoleCode.MANAGER)
@router.arguments(RuleSchema)
def update(payload,pid,rid):
    return service.update_rule(pid,rid,payload,actor=current_user,ip_address=request.remote_addr)

@router.route('/manager/foreign-teaching/plans/<int:pid>/activate',methods=['POST'])
@auth_required(RoleCode.MANAGER)
@router.arguments(PlanSchema)
def activate(payload,pid):
    return service.activate(pid,payload,actor=current_user,ip_address=request.remote_addr)
