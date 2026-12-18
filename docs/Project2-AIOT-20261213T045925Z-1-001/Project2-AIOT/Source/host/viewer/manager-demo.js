window.managerUsbStreamUrl = '/stream';

const managerDemoRequest = (() => {
  const employees = new Map([
    ['NV-001', {employee_id:'NV-001', name:'Nguyễn Minh An', role:'employee', version:1}]
  ]);
  let mode = 'attendance', deadline = 0, captureAfter = 0;
  let faceReady = false, deleteTarget = null, deleteReady = false;

  function enter(next, seconds = 180) {
    mode = next;
    deadline = next === 'attendance' ? 0 : Date.now() + seconds * 1000;
    faceReady = false;
  }

  function attendance() {
    deleteTarget = null;
    deleteReady = false;
    enter('attendance');
  }

  async function camera() {
    const response = await fetch('/manager-demo-camera', {cache:'no-store'});
    if (!response.ok) throw new Error();
    return response.json();
  }

  async function captureFor(next, seconds) {
    captureAfter = (await camera()).sequence;
    enter(next, seconds);
  }

  function status(extra = {}) {
    return Response.json({mode, face_ready:faceReady, delete_ready:deleteReady,
      idle_seconds_left:Math.max(0, Math.ceil((deadline - Date.now()) / 1000)), ...extra});
  }

  return async (path, options = {}) => {
    if (deadline && Date.now() >= deadline) {
      attendance();
      if (path === '/status') return status({message:'Phiên đã hết hạn.'});
    }
    const verifying = mode === 'authenticating' || mode === 'reauthenticating';
    if (path === '/status') {
      if (verifying || (mode === 'enrolling' && !faceReady)) {
        const requestedDeadline = deadline;
        const {sequence, present} = await camera();
        if (deadline !== requestedDeadline) return status();
        if (deadline && Date.now() >= deadline) {
          attendance();
          return status({message:'Phiên đã hết hạn.'});
        }
        if (present && sequence > captureAfter) {
          if (verifying) {
            deleteReady = mode === 'reauthenticating';
            enter('manager');
            return status({employees:[...employees.values()]});
          }
          faceReady = true;
        }
      }
      return status();
    }
    if (path !== '/manager') return Response.json({}, {status:404});
    const {action, employee_id, version, confirmed, kind, expected_version, name, role} = JSON.parse(options.body);
    if (action === 'exit') {
      attendance();
      return status();
    }
    if (action === 'start' && mode === 'attendance') {
      await captureFor('authenticating', 120);
      return status();
    }
    if (action === 'list' && mode === 'manager' && !deleteReady) {
      enter('manager');
      return status({employees:[...employees.values()]});
    }
    if (action === 'cancel' && ['enrolling', 'manager', 'reauthenticating'].includes(mode)) {
      deleteReady = false;
      deleteTarget = null;
      enter('manager');
      return status();
    }
    if (action === 'enroll' && mode === 'manager' && !deleteReady) {
      await captureFor('enrolling', 180);
      return status();
    }
    const employee = employees.get(employee_id);
    const editingProfile = kind === 'update' && mode === 'manager' && !deleteReady;
    const enrolling = kind === 'create' && mode === 'enrolling' && faceReady;
    if (action === 'change' && (editingProfile || enrolling)) {
      const updating = editingProfile && employee?.version === expected_version;
      const creating = enrolling && !employee && expected_version === 0;
      if (updating || creating) {
        employees.set(employee_id, {employee_id, name, role, version:expected_version + 1});
        enter('manager');
        return status({change_committed:true, message:'Đã lưu trong phiên này.'});
      }
      return status({message:'Mã nhân viên đã tồn tại hoặc dữ liệu đã thay đổi.'});
    }
    if (action === 'delete_begin' && mode === 'manager' && !deleteReady && confirmed && employee?.version === version) {
      deleteTarget = employee_id;
      await captureFor('reauthenticating', 120);
      return status();
    }
    if (action === 'remove' && mode === 'manager' && deleteReady) {
      employees.delete(deleteTarget);
      deleteTarget = null;
      deleteReady = false;
      enter('manager');
      return status({change_committed:true, message:'Đã ngừng hoạt động trong phiên này.'});
    }
    return Response.json({}, {status:409});
  };
})();
