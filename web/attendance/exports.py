"""CSV presentation of the same selected/labelled rows shown by the website."""
import csv

from django.http import HttpResponse


def attendance_csv(rows, start, end):
    response = HttpResponse(content_type='text/csv; charset=utf-8', headers={
        'Content-Disposition': f'attachment; filename="attendance-{start}-{end}.csv"',
    })
    writer = csv.writer(response)
    writer.writerow(['Employee ID', 'Name', 'Date', 'Check-in', 'Check-out', 'Status'])
    for row in rows:
        # Quote user-controlled text that spreadsheet applications could execute.
        identity, name = ("'" + value if value.startswith(('\t', '\r', '\n')) or value.lstrip().startswith(('=', '+', '-', '@')) else value
                          for value in (row['employee']['id'], row['employee']['name']))
        writer.writerow([identity, name, row['date_iso'], row['check_in'], row['check_out'], '; '.join(row['statuses'])])
    return response
