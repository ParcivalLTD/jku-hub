# myJKU response shapes (types only)

From the 2026-11-27 capture; values replaced by types.

## `GET /api2/student/certificates`

```json
{
 "certificates": {
  "<term>": [
   {
    "uniqueId": "str",
    "type": "enum:COURSE_CERTIFICATE",
    "certId": "int",
    "examDate": "datetime",
    "studyPartShortDesc": "str",
    "studyPartLongDesc": "str",
    "studyTypeDesc": "str",
    "curriculumId": "int",
    "grade": {
     "shortForm": "numstr",
     "description": "str",
     "positive": "bool",
     "numeric": "bool",
     "gpaRelevant": "bool",
     "gpaValue": "int",
     "generalCategory": "bool"
    },
    "ects": "float",
    "hoursPerWeek": "float",
    "subject": "null",
    "steopInterim": "bool",
    "steopInterimInfoUrl": "null",
    "extInfo": "null",
    "course": {
     "appointments": [],
     "courseClass": {
      "courseClassId": "int",
      "courseClassType": "str",
      "shortName": "str",
      "name": "str",
      "isInGlobalWhitelist": "bool",
      "ects": "float",
      "hoursPerWeek": "float",
      "tags": []
     },
     "courseClassVariant": {
      "shortForm": "str",
      "title": "str"
     },
     "courseNr": "numstr",
     "headTeachers": [],
     "assistantTeachers": [],
     "subtitle": "str",
     "termId": "str",
     "url": "str(empty)",
     "evalStatus": "null"
    }
   },
   "…len=13"
  ],
  "<term>": [
   {
    "uniqueId": "str",
    "type": "enum:COURSE_CERTIFICATE",
    "certId": "int",
    "examDate": "datetime",
    "studyPartShortDesc": "str",
    "studyPartLongDesc": "str",
    "studyTypeDesc": "str",
    "curriculumId": "int",
    "grade": {
     "shortForm": "numstr",
     "description": "str",
     "positive": "bool",
     "numeric": "bool",
     "gpaRelevant": "bool",
     "gpaValue": "int",
     "generalCategory": "bool"
    },
    "ects": "float",
    "hoursPerWeek": "float",
    "subject": "null",
    "steopInterim": "bool",
    "steopInterimInfoUrl": "null",
    "extInfo": "null",
    "course": {
     "appointments": [],
     "courseClass": {
      "courseClassId": "int",
      "courseClassType": "str",
      "shortName": "str",
      "name": "str",
      "isInGlobalWhitelist": "bool",
      "ects": "float",
      "hoursPerWeek": "float",
      "tags": []
     },
     "courseClassVariant": {
      "shortForm": "str",
      "title": "str"
     },
     "courseNr": "numstr",
     "headTeachers": [],
     "assistantTeachers": [],
     "subtitle": "null",
     "termId": "str",
     "url": "str(empty)",
     "evalStatus": "null"
    }
   },
   "…len=14"
  ]
 },
 "gradeStats": {
  "gpa": "float",
  "numericGrades": [
   {
    "gradeName": "str",
    "gradeCount": "int"
   },
   "…len=5"
  ],
  "nonNumericGrades": [
   {
    "gradeName": "str",
    "gradeCount": "int"
   },
   "…len=4"
  ]
 }
}
```

## `GET /api2/assignment/{term}`

```json
[
 {
  "studentAssignmentCourse": {
   "course": {
    "appointments": [],
    "courseClass": {
     "courseClassId": "int",
     "courseClassType": "str",
     "shortName": "str",
     "name": "str",
     "isInGlobalWhitelist": "bool",
     "ects": "float",
     "hoursPerWeek": "float",
     "tags": []
    },
    "courseClassVariant": {
     "shortForm": "str",
     "title": "str"
    },
    "courseNr": "numstr",
    "headTeachers": [
     {
      "firstName": "str",
      "lastName": "str"
     },
     "…len=1"
    ],
    "assistantTeachers": [],
    "subtitle": "str",
    "termId": "str",
    "url": "str(empty)",
    "evalStatus": "null"
   },
   "language": "null",
   "courseRhythm": "null",
   "infos": "null",
   "infoLink": "null",
   "email": "null",
   "organisationalHint": "null"
  },
  "instituteName": "null",
  "moodleUrl": "null",
  "unregisterDeadline": "null",
  "kusssActionAssignmentResults": "null",
  "unregistrationPossibleIndicator": "null",
  "studienhandbuchUrl": "null",
  "mandatorySteopCourse": "bool",
  "kusssActionSteopInfo": "null",
  "evalStatus": {
   "participated": "bool",
   "begin": "datetime",
   "end": "datetime",
   "status": "enum:INACTIVE"
  },
  "messages": [],
  "schedule": [],
  "urls": [],
  "files": [],
  "issues": [],
  "repetitionEvaluatorIssues": [],
  "studyPartDesc": "null",
  "examAction": "bool",
  "assigned": "bool"
 },
 "…len=12"
]
```

## `GET /api2/exam/course?selected=ASSIGNMENTS`

```json
[
 {
  "courseClassVariantTitle": "str",
  "courseNr": "numstr",
  "courseParticipant": "null",
  "courseSubtitle": "null",
  "termId": "str",
  "courseType": "enum:VO",
  "courseTypeLongForm": "null",
  "examAction": "null",
  "examDateBegin": "datetime",
  "examDateEnd": "datetime",
  "examInfo": "null",
  "examMode": "str",
  "examRegistrationState": "str",
  "studyPartDesc": "null",
  "examRegistrationPeriod": {
   "activeRegsCount": "int",
   "examRegistrationBegin": "null",
   "examRegistrationEnd": "null",
   "examRegistrationPeriodUrl": "null",
   "examUnregistrationDeadline": "datetime",
   "maxRegistrations": "int",
   "maxRegistrationsIndicator": "bool",
   "outOfPeriodIndicator": "bool"
  },
  "examText1": "null",
  "kusssActionSzExaminationList": "null",
  "location": "str",
  "mainExaminer": [],
  "extExaminer": [],
  "notVisibleIndicator": "null",
  "pastExamIndicator": "bool",
  "issuesIndicator": "str",
  "issues": "null",
  "repetitionEvaluatorIssues": "null",
  "examId": "int",
  "changeStudyPartAllowed": "bool"
 },
 "…len=9"
]
```

## `GET /api2/student/studies`

```json
[
 {
  "studyDesc": {
   "groupCode": "numstr",
   "shortDesc": "str",
   "longDesc": "str",
   "typeDesc": "str",
   "inscriptionState": "str",
   "inscriptionNr": "int",
   "descriptiveCode": "null",
   "steopCompleted": "bool",
   "studyBegin": "datetime",
   "studyEnd": "null",
   "universityDetails": {
    "code": "<redacted>",
    "title": "str"
   },
   "studyId": "numstr",
   "studyHints": []
  },
  "studyPartOptions": [
   {
    "repetitionEvaluatorIssues": "null",
    "selectable": "bool",
    "isPreferredStudyPartOption": "bool",
    "studyPartDesc": {
     "studyPartId": "int",
     "studyPartCode": "numstr",
     "studyPartTerm": "str",
     "studyPartTitle": "str",
     "kusssActionSteopInfo": "url",
     "steopTerm": "str",
     "studyPartShortDesc": "str(empty)"
    },
    "studyHints": [],
    "curriculumId": "int"
   },
   "…len=1"
  ]
 },
 "…len=1"
]
```

## `GET /api2/student/steop/{curriculumId}`

```json
{
 "steopState": "str",
 "steops": [
  {
   "curriculumId": "int",
   "studyPartTitle": "str",
   "steopNimbusType": "str",
   "steopVersion": "str",
   "steopGroups": [
    {
     "steopGroupType": "str",
     "courseClasses": [
      {
       "courseClassId": "int",
       "courseClassType": "str",
       "shortName": "str",
       "name": "str",
       "isInGlobalWhitelist": "bool",
       "ects": "float",
       "hoursPerWeek": "float",
       "tags": [
        "str",
        "…len=1"
       ]
      },
      "…len=22"
     ],
     "subjects": [],
     "requiredEcts": "float",
     "requiredGrades": "null",
     "completedEcts": "float",
     "completedGrades": "null",
     "ruleId": "null",
     "subSteopGroups": []
    },
    "…len=2"
   ],
   "upcomingSteopVersion": "null",
   "upcomingSteopGroups": "null",
   "upcomingSteopGroupStartDate": "null",
   "studentRelevantSteopVersion": "str"
  },
  "…len=1"
 ]
}
```

## `GET /api2/student/availableTerms`

```json
[
 {
  "termId": "str",
  "availabilityPeriod": {
   "startDate": "datetime",
   "endDate": "datetime"
  },
  "semesterPeriod": {
   "startDate": "datetime",
   "endDate": "datetime"
  },
  "extendedSemesterPeriod": {
   "startDate": "datetime",
   "endDate": "datetime"
  },
  "admissionsPeriod": {
   "startDate": "datetime",
   "endDate": "datetime"
  },
  "normalPaymentPeriod": {
   "startDate": "datetime",
   "endDate": "datetime"
  },
  "coursesPeriod": {
   "startDate": "datetime",
   "endDate": "datetime"
  },
  "coursesAllocationPeriod": {
   "startDate": "datetime",
   "endDate": "datetime"
  },
  "mainRegistrationPeriod": {
   "startDate": "datetime",
   "endDate": "datetime"
  },
  "studentStandardTermPeriod": {
   "startDate": "datetime",
   "endDate": "datetime"
  },
  "studentAndGuestAvailabilityPeriod": {
   "startDate": "datetime",
   "endDate": "datetime"
  }
 },
 "…len=10"
]
```

## `GET /api2/calendar/cockpit/termInfo`

```json
{
 "assignmentCount": "int",
 "ectsSum": "float",
 "termId": "str",
 "termBegin": "datetime",
 "termEnd": "datetime",
 "termCoursesBegin": "datetime",
 "termCoursesEnd": "datetime"
}
```
