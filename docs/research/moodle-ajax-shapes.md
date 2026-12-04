# Moodle AJAX response shapes (types only)

From the 2026-11-27 capture. Values replaced by types; enum-like values kept.

## `core_calendar_get_action_events_by_timesort` 

Request args: `{"limitnum": "int", "timesortfrom": "int", "timesortto": "int", "limittononsuspendedevents": "bool"}`

```json
{
 "events": [
  {
   "id": "int",
   "name": "str",
   "description": "str",
   "descriptionformat": "int",
   "location": "str(empty)",
   "categoryid": "null",
   "groupid": "null",
   "userid": "null",
   "repeatid": "null",
   "eventcount": "null",
   "component": "enum:mod_assign",
   "modulename": "str",
   "activityname": "str",
   "activitystr": "str",
   "instance": "int",
   "eventtype": "enum:due",
   "timestart": "int",
   "timeduration": "int",
   "timesort": "int",
   "timeusermidnight": "int",
   "visible": "int",
   "timemodified": "int",
   "overdue": "bool",
   "icon": {
    "key": "<redacted>",
    "component": "enum:assign",
    "alttext": "str",
    "iconurl": "url",
    "iconclass": "str",
    "purpose": "str"
   },
   "course": {
    "id": "int",
    "fullname": "str",
    "shortname": "str",
    "idnumber": "str",
    "summary": "str",
    "summaryformat": "int",
    "startdate": "int",
    "enddate": "int",
    "visible": "bool",
    "showactivitydates": "bool",
    "showcompletionconditions": "null",
    "pdfexportfont": "str(empty)",
    "fullnamedisplay": "str",
    "viewurl": "url",
    "courseimage": "str",
    "progress": "int",
    "hasprogress": "bool",
    "isfavourite": "bool",
    "hidden": "bool",
    "showshortname": "bool",
    "coursecategory": "str"
   },
   "subscription": {
    "displayeventsource": "bool"
   },
   "canedit": "bool",
   "candelete": "bool",
   "deleteurl": "url",
   "editurl": "url",
   "viewurl": "url",
   "formattedtime": "str",
   "formattedlocation": "str(empty)",
   "isactionevent": "bool",
   "iscourseevent": "bool",
   "iscategoryevent": "bool",
   "groupname": "null",
   "normalisedeventtype": "str",
   "normalisedeventtypetext": "str",
   "action": {
    "name": "str",
    "url": "url",
    "itemcount": "int",
    "actionable": "bool",
    "showitemcount": "bool"
   },
   "purpose": "str",
   "branded": "bool",
   "url": "url"
  },
  "…len=6"
 ],
 "firstid": "int",
 "lastid": "int"
}
```

## `core_course_get_enrolled_courses_by_timeline_classification` 

Request args: `{"offset": "int", "limit": "int", "classification": "str", "sort": "str", "customfieldname": "str(empty)", "customfieldvalue": "str(empty)", "requiredfields": ["str", "\u2026len=7"]}`

```json
{
 "courses": [
  {
   "id": "int",
   "fullname": "str",
   "shortname": "str",
   "idnumber": "str",
   "summary": "str(empty)",
   "summaryformat": "int",
   "startdate": "int",
   "enddate": "int",
   "visible": "bool",
   "showactivitydates": "bool",
   "showcompletionconditions": "null",
   "pdfexportfont": "str(empty)",
   "fullnamedisplay": "str",
   "viewurl": "url",
   "courseimage": "str",
   "progress": "int",
   "hasprogress": "bool",
   "isfavourite": "bool",
   "hidden": "bool",
   "showshortname": "bool",
   "coursecategory": "str"
  },
  "…len=11"
 ],
 "nextoffset": "int"
}
```

## `core_courseformat_get_state` (`data` is a JSON-encoded string; decoded shape below)

Request args: `{"courseid": "int"}`

```json
{
 "course": {
  "id": "numstr",
  "numsections": "int",
  "sectionlist": [
   "numstr",
   "…len=3"
  ],
  "editmode": "bool",
  "highlighted": "str",
  "baseurl": "url",
  "statekey": "str",
  "maxbytes": "numstr",
  "maxbytestext": "str"
 },
 "section": [
  {
   "id": "numstr",
   "section": "int",
   "number": "int",
   "title": "str",
   "hassummary": "bool",
   "rawtitle": "str",
   "cmlist": [
    "numstr",
    "…len=4"
   ],
   "visible": "bool",
   "current": "bool",
   "indexcollapsed": "bool",
   "contentcollapsed": "bool",
   "hasrestrictions": "bool",
   "bulkeditable": "bool",
   "component": "null",
   "itemid": "null",
   "parentsectionid": "null",
   "sectionurl": "url"
  },
  "…len=3"
 ],
 "cm": [
  {
   "id": "numstr",
   "anchor": "str",
   "name": "str",
   "visible": "bool",
   "stealth": "bool",
   "sectionid": "numstr",
   "sectionnumber": "int",
   "uservisible": "bool",
   "hascmrestrictions": "bool",
   "modname": "enum:Datei",
   "indent": "int",
   "groupmode": "int",
   "module": "str",
   "plugin": "str",
   "hasdelegatedsection": "bool",
   "accessvisible": "bool",
   "url": "url",
   "istrackeduser": "bool",
   "allowstealth": "bool"
  },
  "…len=9"
 ]
}
```

## `message_popup_get_popup_notifications` 

Request args: `{"limit": "int", "offset": "int", "useridto": "numstr"}`

```json
{
 "notifications": [],
 "unreadcount": "int"
}
```
