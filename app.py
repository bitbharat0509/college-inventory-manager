from flask import Flask, render_template, request, jsonify, session, redirect, url_for
from functools import wraps
import firebase_admin
from firebase_admin import credentials, firestore
import os
import json
from datetime import datetime
import qrcode
import io
import base64
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'campus-inventory-secret-2024')

# ─── Firebase Init ────────────────────────────────────────────────────────────
# Place your Firebase service account JSON as 'serviceAccountKey.json' in root
# OR set FIREBASE_CREDENTIALS env var with the JSON string
try:
    if os.path.exists('serviceAccountKey.json'):
        cred = credentials.Certificate('serviceAccountKey.json')
    else:
        cred_dict = json.loads(os.environ.get('FIREBASE_CREDENTIALS', '{}'))
        cred = credentials.Certificate(cred_dict)
    firebase_admin.initialize_app(cred)
    db = firestore.client()
    FIREBASE_AVAILABLE = True
except Exception as e:
    print(f"Firebase not configured: {e}")
    FIREBASE_AVAILABLE = False
    db = None

# ─── Demo Users (replace with Firestore in production) ───────────────────────
DEMO_USERS = {

    'admin@campus.edu': {
        'password': 'admin123',
        'role': 'admin',
        'name': 'Admin User'
    },

    'staff@campus.edu': {
        'password': 'staff123',
        'role': 'staff',
        'name': 'Staff Member'
    },

    'labstaff@campus.edu': {
        'password': 'lab123',
        'role': 'staff',
        'name': 'Lab Staff'
    },

    'physics@campus.edu': {
        'password': 'physics123',
        'role': 'staff',
        'name': 'Physics Department'
    },

    'library@campus.edu': {
        'password': 'library123',
        'role': 'staff',
        'name': 'Library Staff'
    }

}

# ─── In-memory fallback store ─────────────────────────────────────────────────
DEMO_ITEMS = [
    {'id': 'ITEM001', 'name': 'Dell Laptop', 'category': 'Electronics', 'quantity': 15,
     'department': 'Computer Science', 'status': 'Available', 'threshold': 5,
     'created_at': '2024-01-10', 'updated_at': '2024-01-10'},
    {'id': 'ITEM002', 'name': 'Projector', 'category': 'Electronics', 'quantity': 3,
     'department': 'Physics', 'status': 'In Use', 'threshold': 2,
     'created_at': '2024-01-11', 'updated_at': '2024-01-11'},
    {'id': 'ITEM003', 'name': 'Lab Chair', 'category': 'Furniture', 'quantity': 50,
     'department': 'Chemistry', 'status': 'Available', 'threshold': 10,
     'created_at': '2024-01-12', 'updated_at': '2024-01-12'},
    {'id': 'ITEM004', 'name': 'Microscope', 'category': 'Lab Equipment', 'quantity': 2,
     'department': 'Biology', 'status': 'Damaged', 'threshold': 3,
     'created_at': '2024-01-13', 'updated_at': '2024-01-13'},
    {'id': 'ITEM005', 'name': 'Whiteboard', 'category': 'Furniture', 'quantity': 8,
     'department': 'Mathematics', 'status': 'Available', 'threshold': 2,
     'created_at': '2024-01-14', 'updated_at': '2024-01-14'},
    {'id': 'ITEM006', 'name': 'HP Printer', 'category': 'Electronics', 'quantity': 4,
     'department': 'Administration', 'status': 'Available', 'threshold': 2,
     'created_at': '2024-01-15', 'updated_at': '2024-01-15'},
]
DEMO_LOGS = []
DEMO_REQUESTS = []

# ─── Auth Helpers ─────────────────────────────────────────────────────────────
def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated

def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user' not in session:
            return redirect(url_for('login'))
        if session['user'].get('role') != 'admin':
            return jsonify({'error': 'Admin access required'}), 403
        return f(*args, **kwargs)
    return decorated

# ─── DB Helpers ───────────────────────────────────────────────────────────────
def get_items():
    if FIREBASE_AVAILABLE:
        docs = db.collection('inventory').stream()
        return [{'id': d.id, **d.to_dict()} for d in docs]
    return DEMO_ITEMS.copy()

def get_item(item_id):
    if FIREBASE_AVAILABLE:
        doc = db.collection('inventory').document(item_id).get()
        return {'id': doc.id, **doc.to_dict()} if doc.exists else None
    return next((i for i in DEMO_ITEMS if i['id'] == item_id), None)

def save_item(item_id, data):
    if FIREBASE_AVAILABLE:
        db.collection('inventory').document(item_id).set(data)
    else:
        existing = next((i for i in DEMO_ITEMS if i['id'] == item_id), None)
        if existing:
            existing.update(data)
        else:
            DEMO_ITEMS.append({'id': item_id, **data})

def delete_item_db(item_id):
    if FIREBASE_AVAILABLE:
        db.collection('inventory').document(item_id).delete()
    else:
        global DEMO_ITEMS
        DEMO_ITEMS = [i for i in DEMO_ITEMS if i['id'] != item_id]

def log_action(action, item_id, item_name, user):
    entry = {
        'action': action,
        'item_id': item_id,
        'item_name': item_name,
        'user': user,
        'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    }
    if FIREBASE_AVAILABLE:
        db.collection('activity_logs').add(entry)
    else:
        DEMO_LOGS.insert(0, entry)
        if len(DEMO_LOGS) > 100:
            DEMO_LOGS.pop()

def get_logs():
    if FIREBASE_AVAILABLE:
        docs = db.collection('activity_logs').order_by('timestamp', direction=firestore.Query.DESCENDING).limit(50).stream()
        return [d.to_dict() for d in docs]
    return DEMO_LOGS[:50]

# ─── Routes ───────────────────────────────────────────────────────────────────
@app.route('/')
def index():
    if 'user' in session:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        data = request.get_json()
        email = data.get('email', '').strip()
        password = data.get('password', '')
        user = DEMO_USERS.get(email)
        if user and user['password'] == password:
            session['user'] = {'email': email, 'role': user['role'], 'name': user['name']}
            return jsonify({'success': True, 'role': user['role'], 'name': user['name']})
        return jsonify({'success': False, 'error': 'Invalid credentials'}), 401
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

@app.route('/dashboard')
@login_required
def dashboard():
    return render_template('dashboard.html', user=session['user'])

@app.route('/inventory')
@login_required
def inventory():
    return render_template('inventory.html', user=session['user'])

@app.route('/reports')
@login_required
def reports():
    return render_template('reports.html', user=session['user'])

@app.route('/logs')
@login_required
def logs():
    return render_template('logs.html', user=session['user'])
# ─── API Endpoints ────────────────────────────────────────────────────────────
@app.route('/api/items', methods=['GET'])
@login_required
def api_get_items():
    items = get_items()
    search = request.args.get('search', '').lower()
    dept = request.args.get('department', '')
    status = request.args.get('status', '')
    category = request.args.get('category', '')

    if search:
        items = [i for i in items if search in i['name'].lower() or search in i['category'].lower()]
    if dept:
        items = [i for i in items if i.get('department') == dept]
    if status:
        items = [i for i in items if i.get('status') == status]
    if category:
        items = [i for i in items if i.get('category') == category]

    return jsonify(items)

@app.route('/api/items', methods=['POST'])
@admin_required
def api_add_item():
    data = request.get_json()

    if not data:
        return jsonify({'error': 'Invalid request body'}), 400

    item_id = data.get('id', '').strip()

    if not item_id:
        return jsonify({'error': 'Item ID is required'}), 400

    required_fields = ['name', 'category', 'quantity', 'department', 'status']

    for field in required_fields:
        if not data.get(field):
            return jsonify({'error': f'{field.capitalize()} is required'}), 400

    existing = get_item(item_id)

    if existing:
        return jsonify({'error': 'Item ID already exists'}), 409

    try:
        quantity = int(data['quantity'])
        threshold = int(data.get('threshold', 5))
    except (ValueError, TypeError):
        return jsonify({'error': 'Quantity and threshold must be numbers'}), 400

    if quantity < 0:
        return jsonify({'error': 'Quantity cannot be negative'}), 400

    now = datetime.now().strftime('%Y-%m-%d')

    item = {
        'name': data['name'].strip(),
        'category': data['category'],
        'quantity': quantity,
        'department': data['department'],
        'status': data['status'],
        'threshold': threshold,
        'created_at': now,
        'updated_at': now,
    }

    save_item(item_id, item)

    log_action(
        'ADD',
        item_id,
        data['name'].strip(),
        session['user']['email']
    )

    return jsonify({
        'success': True,
        'id': item_id
    })

@app.route('/api/items/<item_id>', methods=['GET'])
# REQUEST SYSTEM

@app.route('/api/requests', methods=['POST'])
@login_required
def api_create_request():

    data = request.get_json()

    item = get_item(data.get('item_id'))

    if not item:
        return jsonify({'error': 'Item not found'}), 404

    request_entry = {
        'item_id': item['id'],
        'item_name': item['name'],
        'requested_by': session['user']['email'],
        'reason': data.get('reason', ''),
        'quantity': data.get('quantity', 1),
        'status': 'Pending',
        'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    }

    DEMO_REQUESTS.insert(0, request_entry)

    log_action(
        'REQUEST',
        item['id'],
        item['name'],
        session['user']['email']
    )

    return jsonify({
        'success': True
    })


@app.route('/api/requests', methods=['GET'])
@login_required
def api_get_requests():

    if session['user']['role'] != 'admin':
        return jsonify({
            'error': 'Admin access required'
        }), 403

    return jsonify(DEMO_REQUESTS)
@login_required
def api_get_item(item_id):
    item = get_item(item_id)
    if not item:
        return jsonify({'error': 'Not found'}), 404
    return jsonify(item)

@app.route('/api/items/<item_id>', methods=['PUT'])
@login_required
def api_update_item(item_id):
    data = request.get_json()
    existing = get_item(item_id)
    if not existing:
        return jsonify({'error': 'Not found'}), 404

    role = session['user']['role']
    if role == 'staff':
        allowed = ['quantity', 'status']
        update = {k: v for k, v in data.items() if k in allowed}
    else:
        update = data

    update['updated_at'] = datetime.now().strftime('%Y-%m-%d')
    if 'quantity' in update:
        update['quantity'] = int(update['quantity'])
    if 'threshold' in update:
        update['threshold'] = int(update['threshold'])

    existing.update(update)
    save_item(item_id, {k: v for k, v in existing.items() if k != 'id'})
    log_action('UPDATE', item_id, existing['name'], session['user']['email'])
    return jsonify({'success': True})

@app.route('/api/items/<item_id>', methods=['DELETE'])
@admin_required
def api_delete_item(item_id):
    item = get_item(item_id)
    if not item:
        return jsonify({'error': 'Not found'}), 404
    name = item['name']
    delete_item_db(item_id)
    log_action('DELETE', item_id, name, session['user']['email'])
    return jsonify({'success': True})

@app.route('/api/stats', methods=['GET'])
@login_required
def api_stats():
    items = get_items()
    total = len(items)
    total_qty = sum(i.get('quantity', 0) for i in items)

    categories = {}
    for i in items:
        cat = i.get('category', 'Other')
        categories[cat] = categories.get(cat, 0) + 1

    status_counts = {'Available': 0, 'In Use': 0, 'Damaged': 0}
    for i in items:
        s = i.get('status', 'Available')
        status_counts[s] = status_counts.get(s, 0) + 1

    departments = {}
    for i in items:
        dept = i.get('department', 'Other')
        departments[dept] = departments.get(dept, 0) + i.get('quantity', 0)

    low_stock = [i for i in items if i.get('quantity', 0) <= i.get('threshold', 5)]

    return jsonify({
        'total_items': total,
        'total_quantity': total_qty,
        'categories': categories,
        'status_counts': status_counts,
        'departments': departments,
        'low_stock': low_stock,
        'low_stock_count': len(low_stock),
    })

@app.route('/api/qr/<item_id>', methods=['GET'])
@login_required
def api_qr(item_id):
    item = get_item(item_id)
    if not item:
        return jsonify({'error': 'Not found'}), 404

    qr_data = json.dumps({'id': item_id, 'name': item['name'], 'department': item.get('department')})
    qr = qrcode.QRCode(version=1, box_size=8, border=2)
    qr.add_data(qr_data)
    qr.make(fit=True)
    img = qr.make_image(fill_color='#0f172a', back_color='white')
    buf = io.BytesIO()
    img.save(buf, format='PNG')
    b64 = base64.b64encode(buf.getvalue()).decode()
    return jsonify({'qr': f'data:image/png;base64,{b64}', 'item': item})

@app.route('/api/logs', methods=['GET'])
@login_required
def api_logs():
    return jsonify(get_logs())

@app.route('/api/session', methods=['GET'])
def api_session():
    if 'user' in session:
        return jsonify({'logged_in': True, 'user': session['user']})
    return jsonify({'logged_in': False})

if __name__ == '__main__':
    app.run(debug=True, port=5000)
