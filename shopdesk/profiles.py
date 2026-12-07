"""Shop-type profiles: terminology, equipment fields, statuses and templates applied during onboarding.

One shared data model; profiles only change labels, default fields and suggested workflow.
"""

# (name, customer-facing label, is_closed)
DEFAULT_STATUSES = [
    ("New / Checked In", "Received", 0),
    ("Awaiting Diagnosis", "Diagnosis in progress", 0),
    ("Awaiting Customer Approval", "Waiting for your approval", 0),
    ("Approved / Ready for Repair", "Approved", 0),
    ("In Progress", "Repair in progress", 0),
    ("Waiting for Parts", "Waiting for parts", 0),
    ("Quality Check / Testing", "Testing", 0),
    ("Ready for Pickup", "Ready for pickup", 0),
    ("Completed / Closed", "Completed", 1),
    ("Cancelled", "Cancelled", 1),
]


def _f(key, label, kind="text"):
    return {"key": key, "label": label, "type": kind}


PROFILES = {
    "computer": {
        "label": "Computer / electronics repair",
        "terminology": {"item": "Device", "items": "Devices"},
        "equipment_fields": [
            _f("device_type", "Device type"), _f("manufacturer", "Manufacturer"), _f("model", "Model"),
            _f("serial_number", "Serial number"), _f("operating_system", "Operating system"),
            _f("accessories", "Accessories received"),
        ],
        "intake_checklist": ["Power adapter received", "Password / PIN noted", "Data backup discussed", "Photos taken"],
        "service_templates": ["Diagnostic fee", "OS reinstall", "Virus / malware removal", "Data backup", "Screen replacement"],
    },
    "phone": {
        "label": "Phone / tablet repair",
        "terminology": {"item": "Device", "items": "Devices"},
        "equipment_fields": [
            _f("manufacturer", "Manufacturer"), _f("model", "Model"), _f("imei_serial", "IMEI / serial number"),
            _f("damage", "Damage / condition"), _f("accessories", "Accessories received"),
        ],
        "intake_checklist": ["Passcode removed or noted", "Find My / account lock off", "SIM and case removed", "Pre-existing damage photographed"],
        "service_templates": ["Screen replacement", "Battery replacement", "Charge port repair", "Water damage assessment"],
    },
    "bicycle": {
        "label": "Bicycle repair",
        "terminology": {"item": "Bike", "items": "Bikes"},
        "equipment_fields": [
            _f("bike_type", "Bike type"), _f("brand", "Brand"), _f("model", "Model"),
            _f("frame_number", "Frame number"), _f("wheel_size", "Wheel size"),
            _f("components", "Components and condition"), _f("requested_service", "Requested service"),
        ],
        "intake_checklist": ["Accessories (lights, bags) noted", "Tire condition checked", "Brakes checked", "Photos taken"],
        "service_templates": ["Basic tune-up", "Full overhaul", "Flat repair", "Brake adjustment", "Drivetrain clean"],
    },
    "small_engine": {
        "label": "Small engine / equipment repair",
        "terminology": {"item": "Equipment", "items": "Equipment"},
        "equipment_fields": [
            _f("equipment_type", "Equipment type"), _f("manufacturer", "Manufacturer"), _f("model", "Model"),
            _f("engine_model", "Engine model"), _f("serial_number", "Serial number"),
            _f("engine_hours", "Engine hours", "number"), _f("fuel_condition", "Fuel / equipment condition"),
        ],
        "intake_checklist": ["Fuel drained or noted", "Blade / attachments removed", "Spark plug checked", "Photos taken"],
        "service_templates": ["Annual tune-up", "Carburetor clean", "Blade sharpening", "Winterization"],
    },
    "appliance": {
        "label": "Appliance repair",
        "terminology": {"item": "Appliance", "items": "Appliances"},
        "equipment_fields": [
            _f("appliance_type", "Appliance type"), _f("brand", "Brand"), _f("model", "Model"),
            _f("serial_number", "Serial number"), _f("symptoms", "Symptoms"),
        ],
        "intake_checklist": ["Model plate photographed", "Warranty status checked", "Access to appliance confirmed"],
        "service_templates": ["Service call", "Diagnostic fee", "Part replacement labor"],
    },
    "general": {
        "label": "General repair",
        "terminology": {"item": "Item", "items": "Items"},
        "equipment_fields": [
            _f("item_type", "Item type"), _f("manufacturer", "Manufacturer / brand"), _f("model", "Model"),
            _f("serial_number", "Serial / identifier"), _f("condition", "Condition at intake"),
        ],
        "intake_checklist": ["Photos taken", "Accessories noted"],
        "service_templates": ["Diagnostic fee", "Standard labor"],
    },
    # Optional profile keys (only this type uses them; every other profile behaves exactly as before):
    #   "statuses"         starter ticket statuses (name, customer label, is_closed); default is DEFAULT_STATUSES
    #   "starter_services" names added to the services catalogue ONCE at shop creation, at price 0.00
    #   "ticket_options"   extra job form fields (location_label, due_time) and "mobile" layout; stored as a setting
    #   "touch_base_presets" quick buttons in the Customer Touch Base popup: label, days or months, prefilled note
    # A name containing "cancel" never offers a touch base; a closed status without it (Completed / Closed) does.
    "auto_tint": {
        "label": "Auto tinting / window film",
        # "ticket"/"tickets" rename every visible "ticket" to "job"; the "eg_*" keys replace the "e.g." example texts.
        "terminology": {
            "item": "Vehicle", "items": "Vehicles", "ticket": "Job", "tickets": "Jobs",
            "eg_vehicle_name": "Name (e.g. 2019 Honda Civic)",
            "eg_job_title": "e.g. Ceramic tint on a 2019 Honda Civic",
            "eg_prefix": "Prefix (optional, e.g. TINT-)",
            "eg_service_name": "e.g. Ceramic tint, front two windows",
            "eg_stock_reason": "e.g. Film roll received from supplier, damaged, count correction",
            "eg_tagline": "e.g. Fast, friendly window tinting since 2009",
            "eg_calendar_item": "e.g. Tint appointment for a 2019 Honda Civic",
            "eg_ledger": "e.g. Film roll purchase",
            "eg_touch_notes": "What to check on, e.g. is the tint still holding up on the rear window?",
        },
        # Extra job form fields and the phone-friendly layout, for this type only.
        "ticket_options": {"location_label": "Where will job take place", "due_time": True, "mobile": True},
        "equipment_fields": [
            _f("year", "Year", "number"), _f("make", "Make"), _f("model", "Model"), _f("color", "Color"),
            _f("license_plate", "License plate"), _f("vin", "VIN (optional)"),
            # The vehicle record is the only place with custom fields; these describe the most recent tint job.
            _f("film_brand", "Film brand (latest job)"), _f("film_type", "Film type (latest job)"),
            _f("shade_percent", "Shade percentage (latest job)", "number"), _f("warranty_term", "Warranty term (latest job)"),
        ],
        "intake_checklist": [],
        "service_templates": ["Full vehicle tint", "Front two windows", "Rear windows", "Windshield strip",
                              "Full windshield", "Sunroof", "Old tint removal"],
        "starter_services": ["Full vehicle tint", "Front two windows", "Rear windows", "Windshield strip",
                             "Full windshield", "Sunroof", "Old tint removal"],
        "statuses": [
            ("Quote Requested", "Quote requested", 0),
            ("Scheduled", "Appointment scheduled", 0),
            ("Checked In", "Vehicle checked in", 0),
            ("In Progress", "Tinting in progress", 0),
            ("Quality Check", "Quality check", 0),
            ("Ready for Pickup", "Ready for pickup", 0),
            ("Completed / Closed", "Completed", 1),
            ("Cancelled / No-show", "Cancelled", 1),
        ],
        "touch_base_presets": [
            {"label": "1 week check-in", "days": 7,
             "note": "1 week check-in: confirm the film has cured, with no bubbles, peeling or lifting edges, and the customer is happy."},
            {"label": "6 month check-in", "months": 6,
             "note": "6 month check-in: ask how the tint is holding up and whether they need anything."},
            {"label": "1 year check-in", "months": 12,
             "note": "1 year check-in: ask how the tint is holding up and remind them of their warranty."},
        ],
    },
    "printing_3d": {
        "label": "3D printing",
        "terminology": {"item": "Item", "items": "Items"},
        "equipment_fields": [_f("item_type", "Type"), _f("model", "Model / design name")],
        "intake_checklist": [],
        "service_templates": ["Custom print", "Replacement part", "Design / CAD work", "Bulk run", "Marketplace sale"],
        "starter_services": ["Custom print", "Replacement part", "Design / CAD work", "Bulk run", "Marketplace sale"],
        "statuses": [
            ("Quote", "Quote", 0),
            ("Approved", "Approved", 0),
            ("Queued", "In the print queue", 0),
            ("Printing", "Printing", 0),
            ("Post-processing", "Finishing", 0),
            ("Ready", "Ready", 0),
            ("Delivered", "Delivered", 1),
        ],
    },
    "custom": {
        "label": "Other / custom",
        "terminology": {"item": "Item", "items": "Items"},
        "equipment_fields": [
            _f("item_type", "Type"), _f("model", "Model"), _f("serial_number", "Serial / identifier"),
        ],
        "intake_checklist": [],
        "service_templates": [],
    },
}


def shop_type_list():
    return [{"key": k, "label": v["label"]} for k, v in PROFILES.items()]
