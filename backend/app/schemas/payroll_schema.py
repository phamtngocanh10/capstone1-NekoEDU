from marshmallow import Schema, fields, validate


class PayrollMonthSchema(Schema):
    month = fields.String(allow_none=True, load_default=None, validate=validate.Regexp(r'^\d{4}-\d{2}$'))


class SalaryPolicySchema(Schema):
    baseSalary = fields.Integer(required=True,validate=validate.Range(min=0,max=999999999999))
    includedClassCount = fields.Integer(required=True,validate=validate.Range(min=0,max=100))
    extraRate = fields.Integer(required=True,allow_none=True,validate=validate.Range(min=0,max=999999999999))
    extraRateConfirmed = fields.Boolean(load_default=False)
    defaultFromStart = fields.Boolean(load_default=False)
    effectiveFrom = fields.Date(allow_none=True,load_default=None)
    extraClassIds = fields.List(fields.Integer(validate=validate.Range(min=1)),load_default=list,validate=validate.Length(max=100))


class PayrollSettingsSchema(Schema):
    rate = fields.Integer(required=True, allow_none=True, validate=validate.Range(min=0, max=999999999999))
    bonus = fields.Integer(load_default=0, validate=validate.Range(min=0, max=999999999999))
    deduction = fields.Integer(load_default=0, validate=validate.Range(min=0, max=999999999999))
    reason = fields.String(load_default='', validate=validate.Length(max=500))
    salaryPolicy = fields.Nested(SalaryPolicySchema,allow_none=True,load_default=None)


class StaffWorkSchema(Schema):
    status = fields.String(required=True, validate=validate.OneOf(['PRESENT','LATE','ABSENT','SUBSTITUTE','CANCELLED']))
    actualStart = fields.String(allow_none=True, load_default=None, validate=validate.Regexp(r'^\d{2}:\d{2}$'))
    actualEnd = fields.String(allow_none=True, load_default=None, validate=validate.Regexp(r'^\d{2}:\d{2}$'))
    reason = fields.String(load_default='', validate=validate.Length(max=500))


class PayrollPaymentSchema(Schema):
    request_id = fields.String(required=True, validate=validate.Regexp(r'^[A-Za-z0-9_-]{16,80}$'))
    date = fields.Date(required=True)
    method = fields.String(required=True, validate=validate.OneOf(['CASH','BANK_TRANSFER']))
    reference = fields.String(load_default='', validate=validate.Length(max=200))
