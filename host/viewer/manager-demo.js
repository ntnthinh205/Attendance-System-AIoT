const managerDemoRequest = (() => {
  const employees = new Map([
    ['NV-001', {employee_id:'NV-001', name:'Nguyễn Minh An', role:'employee', version:1}]
  ]);
  let mode = 'attendance', deadline = 0, captureAfter = 0;
  let faceReady = false;

  function enter(next, seconds = 180) {
    mode = next;
    deadline = next === 'attendance' ? 0 : Date.now() + seconds * 1000;
    faceReady = false;
  }

  function attendance() {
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
    return Response.json({mode, device_id:'demo-edge', device_name:'Thiết bị mẫu',
      face_ready:faceReady,
      idle_seconds_left:Math.max(0, Math.ceil((deadline - Date.now()) / 1000)), ...extra});
  }

  return async (path, options = {}) => {
    if (deadline && Date.now() >= deadline) {
      attendance();
      if (path === '/status') return status({message:'Phiên đã hết hạn.'});
    }
    const verifying = mode === 'authenticating';
    if (path === '/preview' && ['manager', 'enrolling'].includes(mode)) {
      return fetch('/manager-demo-frame', options);
    }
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
            enter('manager');
            return status({employees:[...employees.values()]});
          }
          faceReady = true;
        }
      }
      return status();
    }
    if (path !== '/admin') return Response.json({}, {status:404});
    const {action, employee_id, confirmed, kind, expected_version, name, role} = JSON.parse(options.body);
    if (action === 'exit') {
      attendance();
      return status();
    }
    if (action === 'start' && mode === 'attendance') {
      await captureFor('authenticating', 120);
      return status();
    }
    if (action === 'list' && mode === 'manager') {
      enter('manager');
      return status({employees:[...employees.values()]});
    }
    if (action === 'cancel' && ['enrolling', 'manager'].includes(mode)) {
      enter('manager');
      return status();
    }
    if (action === 'enroll' && mode === 'manager') {
      await captureFor('enrolling', 180);
      return status();
    }
    const employee = employees.get(employee_id);
    const editingProfile = kind === 'update' && mode === 'manager';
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
    if (action === 'remove' && mode === 'manager' && confirmed && employee?.version === expected_version) {
      employees.delete(employee_id);
      enter('manager');
      return status({change_committed:true, message:'Đã ngừng hoạt động trong phiên này.'});
    }
    return Response.json({}, {status:409});
  };
})();
