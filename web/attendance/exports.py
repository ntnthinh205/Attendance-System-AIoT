"""CSV presentation of the same selected/labelled rows shown by the website."""
import csv

from django.http import HttpResponse

from .selectors import LOCAL_TZ, label_rows


def attendance_csv(attendance, start, end):
    response = HttpResponse(content_type='text/csv; charset=utf-8', headers={
        'Content-Disposition': f'attachment; filename="attendance-{start}-{end}.csv"',
    })
    writer = csv.writer(response)
    writer.writerow(['Employee ID', 'Name', 'Date', 'Check-in', 'Check-out', 'Status'])
    for row in label_rows(attendance.iterator()):
        # Quote user-controlled text that spreadsheet applications could execute.
        identity, name = ("'" + value if value.startswith(('\t', '\r', '\n')) or value.lstrip().startswith(('=', '+', '-', '@')) else value
                          for value in (row['employee_id'], row['employee_name']))
        writer.writerow([identity, name, row['work_date'].isoformat(),
                         row['first_seen'].astimezone(LOCAL_TZ).strftime('%H:%M:%S'),
                         row['last_seen'].astimezone(LOCAL_TZ).strftime('%H:%M:%S'), '; '.join(row['labels'])])
    return response
