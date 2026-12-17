// CVs, profile, interview, improvement, applications, settings, portals, companies, external AI, browser.
export const documents = {
  // Applications
  'applications.stage.ready': 'Ready',
  'applications.stage.submitted': 'Submitted',
  'applications.stage.interview': 'Interview',
  'applications.stage.offer': 'Offer',
  'applications.progress': 'Progress',
  'applications.cv': 'CV: {name}',
  'applications.pendingData': 'Information still to be completed:',
  'applications.awaitingCv': 'The AI has created a CV for this job. Review it before continuing.',
  'applications.viewCv': 'View CV',
  'applications.approve': 'Approve and continue',
  'applications.discard': 'Discard application',
  'applications.readyPost': 'Send your CV through the stated channel and mark the application as submitted.',
  'applications.readyJob': 'Review the application in Chrome, submit it and mark it here as submitted.',
  'applications.notSubmitted': 'Not submitted',
  'applications.removeFromQueueLabel': 'Remove {title} from the queue',
  'applications.removeFromQueue': 'Remove from queue',
  'applications.changeCv': 'Change CV',
  'applications.prepareAgain': 'Prepare again',
  'applications.viewPost': 'View post on {portal}',
  'applications.viewJob': 'View on {portal}',
  'applications.log': 'Log ({count})',
  'applications.empty':
    'There are no applications yet. Select one or more jobs in “Results”: Claude will open each application in your Chrome, attach the CV and stop before submitting it.',
  'applications.count.submitted': 'Submitted',
  'applications.count.interview': 'Interviewing',
  'applications.count.offer': 'With an offer',
  'applications.count.rejected': 'Rejected',
  'applications.section': 'Applications',
  'applications.awaitingMany': '{count} CVs are waiting for your approval.',
  'applications.approveAll': 'Approve all {count}',

  // ApplyDialog
  'applyDialog.title.one': 'Apply to 1 job',
  'applyDialog.title.other': 'Apply to {count} jobs',
  'applyDialog.cvLegend': 'CV to use',
  'applyDialog.default': 'Use the default CV',
  'applyDialog.defaultDesc':
    '“{name}”, except for jobs that already have their own CV or for which another one has been selected.',
  'applyDialog.noCv': 'No CV is available.',
  'applyDialog.create': 'Create a CV for each job',
  'applyDialog.createDesc':
    'The AI tailors it to each job using the data in your profile. It takes longer and uses more of your quota.',
  'applyDialog.needsProfile': 'Requires your professional profile. Complete it in “CV and profile”.',
  'applyDialog.improve': 'Maximise the match first',
  'applyDialog.improveMax': 'Available for up to {max} jobs.',
  'applyDialog.improveDesc':
    'The AI analyses the jobs and asks you once about what is missing from your profile. It then creates a CV for each one. This option uses the most quota.',
  'applyDialog.reviewLegend': 'CV review',
  'applyDialog.askApproval': 'Ask for my approval',
  'applyDialog.askApprovalDesc': 'Each CV waits in “Applications” until you approve it.',
  'applyDialog.noApproval': 'Continue without approval',
  'applyDialog.noApprovalDesc': 'Claude attaches each CV as soon as it has been created.',
  'applyDialog.note':
    'Claude fills in the portal applications in your Chrome and stops before submitting them. For posts, the stated way to apply is shown. You always submit the application yourself.',
  'applyDialog.cancel': 'Cancel',
  'applyDialog.continue': 'Continue',
  'applyDialog.apply': 'Apply',

  // Browser
  'browser.heading': 'Chrome for applying',
  'browser.chosen': 'Applications are opened in “{name}”.',
  'browser.unchosen':
    'If your Claude account has several Chrome browsers connected, you will be asked to choose one the first time you apply.',
  'browser.forget': 'Choose another one next time',

  // Companies
  'companies.heading': 'Companies of interest',
  'companies.intro':
    'Their openings are searched first: on the portals, on their careers page and, if posts are included, on their LinkedIn wall. Jobs from other companies are also shown.',
  'companies.noCareers': 'No careers page',
  'companies.removeLabel': 'Remove {name}',
  'companies.remove': 'Remove',
  'companies.company': 'Company',
  'companies.careers': 'Careers page (optional)',
  'companies.careersPlaceholder': 'careers.company.com',
  'companies.add': 'Add',
  'companies.max': 'The maximum of {max} companies has been reached. Remove one to add another.',
  'companies.duplicate': 'That company is already in the list.',
  'companies.recommendedHeading': 'Recommended companies',
  'companies.recommendedIntro':
    'The AI searches the internet for the companies that hire for {titles} in {locations}, and finds their careers page.',
  'companies.fallbackTitles': 'your job titles',
  'companies.fallbackLocations': 'your locations',
  'companies.recommendAgain': 'Recommend again',
  'companies.recommend': 'Recommend companies',
  'companies.addAll': 'Add all {count}',
  'companies.searching': 'Searching for companies',
  'companies.outdated':
    'These recommendations are for {titles} in {locations}. You have changed the search since then.',
  'companies.openings': 'With recent openings for this type of job.',
  'companies.noOpenings': 'No recent openings confirmed.',
  'companies.added': 'Added',
  'companies.addLabel': 'Add {name}',

  // CvReview
  'cvReview.noCoverage':
    'Add your profile and repeat the review to find out which experience is missing from this CV.',
  'cvReview.coverage': 'It covers {percent} of the relevant experience in your profile.',
  'cvReview.omissions': 'Experience not reflected',
  'cvReview.improvements': 'Improvements',
  'cvReview.discrepancies': 'Does not match your profile',

  // CvSelector
  'cvSelector.label': 'CV',
  'cvSelector.generated': '{name} (created with AI)',

  // Documents
  'documents.profile.heading': 'Professional profile',
  'documents.profile.intro':
    'Your complete career history in Markdown: jobs with dates, projects, tools, achievements, education, languages and contact details. It is the basis for creating your CVs and analysing how well you match each job.',
  'documents.profile.completeHint':
    'Complete the missing information in your profile using the data from a CV or a short questionnaire.',
  'documents.profile.createHint': 'The AI can write your profile from a CV or a short questionnaire.',
  'documents.profile.createHintWithCv':
    'The AI can write your profile from a CV or a short questionnaire, which also takes into account the CVs already uploaded.',
  'documents.profile.completeFromPdf': 'Complete from a PDF CV',
  'documents.profile.createFromPdf': 'Create from a PDF CV',
  'documents.profile.completeWithQuestions': 'Complete with questions',
  'documents.profile.createWithQuestions': 'Create with questions',
  'documents.profile.saveFirst': 'Save your profile changes first.',
  'documents.profile.placeholder':
    '# First name and surname\n\n## Experience\n\n### Job title, company (2021 to 2024)\n- Responsibility or achievement, tools used and result obtained',
  'documents.profile.save': 'Save profile',
  'documents.profile.uploadMd': 'Upload .md file',
  'documents.profile.unsaved': 'Unsaved changes',
  'documents.profile.saved': 'Saved',
  'documents.template.heading': 'Template for AI-created CVs',
  'documents.template.intro':
    'Upload a reference CV. CVs created with AI will adopt its design, structure and style, using the data from your profile. Its data is not copied, and photos and icons are not reproduced.',
  'documents.template.change': 'Change template',
  'documents.template.upload': 'Upload PDF template',
  'documents.template.view': 'View PDF',
  'documents.template.remove': 'Remove template',
  'documents.cvs.heading': 'My CVs',
  'documents.cvs.upload': 'Upload PDF CV',
  'documents.cvs.createGeneral': 'Create a general CV from the profile',
  'documents.cvs.needsProfile': 'Creating a CV requires your professional profile.',
  'documents.cvs.withTemplate': 'Using the format of “{name}”',
  'documents.cvs.creating': 'Creating the CV',
  'documents.cvs.defaultNote':
    'The default CV is used when searching and applying. The text of your CVs and profile is sent to the chosen AI provider.',
  'documents.cvs.default': 'Default',
  'documents.cvs.createdByAi': 'Created with AI on {date}',
  'documents.cvs.uploaded': 'Uploaded on {date}',
  'documents.cvs.warnings': 'Review before using it:',
  'documents.cvs.viewPdf': 'View PDF',
  'documents.cvs.reviewAgain': 'Repeat review',
  'documents.cvs.review': 'Review and improve',
  'documents.cvs.completeProfile': 'Complete my profile with this CV',
  'documents.cvs.createProfile': 'Create my profile with this CV',
  'documents.cvs.makeDefault': 'Use as default',
  'documents.cvs.removeLabel': 'Remove {name}',
  'documents.cvs.remove': 'Remove',
  'documents.cvs.reviewing': 'Reviewing the CV',
  'documents.cvs.empty': 'There are no CVs yet.',

  // Improvement
  'improvement.heading': 'Maximise the match',
  'improvement.intro.single':
    'The AI asks about the experience the job requires that your profile does not include. Answer only with real experience: you will have to explain it in an interview.',
  'improvement.intro.multiple':
    'The AI asks about the experience the jobs require that your profile does not include. Answer only with real experience: you will have to explain it in an interview.',
  'improvement.target': 'Target match',
  'improvement.reached': 'Target reached',
  'improvement.pointsAway.one': '{count} point away from the target',
  'improvement.pointsAway.other': '{count} points away from the target',
  'improvement.gaps': 'Unmet requirements ({count})',
  'improvement.analyzing.one': 'First analysing the requirements of 1 job…',
  'improvement.analyzing.other': 'First analysing the requirements of {count} jobs…',
  'improvement.comparing': 'Comparing your profile with the requirements',
  'improvement.retry': 'Try again',
  'improvement.changes': 'Changes to your profile',
  'improvement.noChanges': 'There are no changes yet.',
  'improvement.viewProfile': 'View the full profile',
  'improvement.finishNow': 'You can finish now or answer the pending questions first.',
  'improvement.noMoreQuestions': 'There are no more questions: this is the maximum achievable with your experience.',
  'improvement.approvalRequired': 'Each CV will wait for your approval in “Applications”.',
  'improvement.approvalNotRequired': 'The applications will be prepared without waiting for your approval.',
  'improvement.backup': 'A copy of the previous profile is kept in the data folder (profile.previous.md).',
  'improvement.saveApply.one': 'Save the profile, create the CV and apply',
  'improvement.saveApply.other': 'Save the profile, create {count} CVs and apply',
  'improvement.saveCreate.one': 'Save the profile and create the CV',
  'improvement.saveCreate.other': 'Save the profile and create {count} CVs',
  'improvement.saveOnly': 'Save only the profile',
  'improvement.cancel': 'Cancel',
  'improvement.discard': 'Discard without saving',

  // Interview
  'interview.q1': 'What are your name and contact details?',
  'interview.h1':
    'Full name, email, phone number, city and professional links, such as LinkedIn or a portfolio.',
  'interview.q2': 'What is your profession and what type of job are you looking for?',
  'interview.h2': 'One or two sentences are enough.',
  'interview.q3': 'What is your work history?',
  'interview.h3':
    'Job title, company and approximate dates of each position. The details are requested in the next round.',
  'interview.q4': 'What are your main skills and which tools do you use?',
  'interview.h4':
    'For example, negotiation, customer service, Excel, SAP or operating machinery. Distinguish between regular use and basic knowledge.',
  'interview.q5': 'What is your educational background?',
  'interview.h5': 'Degrees, courses and certifications, with the institution and year.',
  'interview.q6': 'Which languages do you speak and at what level?',
  'interview.h6': 'Include your native language.',
  'interview.submit': 'Submit answers',
  'interview.skip': 'Skip these questions',
  'interview.progress': '{answered} of {total} answered. Answers are optional.',
  'interview.reading': 'Reading your data and preparing the next questions',
  'interview.retry': 'Try again',
  'interview.answersSaved': 'Your answers have been saved.',
  'interview.noMore': 'There are no more questions: your profile is ready for you to review.',
  'interview.draft': 'Draft of your profile',
  'interview.draftNote':
    'You can save it now or keep answering to complete it. Saving ends the interview and you will be able to edit it by hand.',
  'interview.replaces':
    'It replaces your current profile, of which a copy is kept in the data folder (profile.previous.md).',
  'interview.save': 'Save as my profile',
  'interview.discard': 'Discard the interview',
  'interview.cancel': 'Cancel',

  // ProfileDraft
  'profileDraft.reading': 'Reading the CV and writing your profile',
  'profileDraft.title': 'Draft of your profile from the CV',
  'profileDraft.review': 'Worth reviewing:',
  'profileDraft.after': 'After saving it, you will be able to edit it or complete it with questions.',
  'profileDraft.merged':
    'It includes the data from your current profile and the data provided by the CV. A copy of the previous profile is kept in the data folder (profile.previous.md).',
  'profileDraft.save': 'Save as my profile',
  'profileDraft.retry': 'Try again',
  'profileDraft.discard': 'Discard',

  // Settings (portals)
  'settings.access.open': 'Their jobs can be read without signing in.',
  'settings.access.limited':
    'It blocks the AI or requires signing in: it may give few results. If one agent gets no results, using the other one is recommended.',
  'settings.access.unchecked': 'It could not be checked whether the AI can read their jobs.',
  'settings.heading': 'Portals searched',
  'settings.removeLabel': 'Remove {name}',
  'settings.remove': 'Remove',
  'settings.addWebsite': 'Add another website',
  'settings.websitePlaceholder': 'infojobs.net',
  'settings.add': 'Add',
  'settings.max': 'The maximum of {max} portals has been reached. Remove one to add another.',
  'settings.duplicate': 'That portal is already in the list.',
  'settings.addHint':
    'A larger number of portals increases the duration of the search and reduces the number of jobs reviewed on each one.',
  'settings.recommendedHeading': 'Recommended portals',
  'settings.recommendedIntro':
    'The AI searches the internet for the portals, general and specialised, used for {titles} in {locations}, and checks whether it can read their jobs.',
  'settings.fallbackTitles': 'your job titles',
  'settings.fallbackLocations': 'your locations',
  'settings.recommendAgain': 'Recommend again',
  'settings.recommend': 'Recommend portals',
  'settings.searching': 'Searching for portals',
  'settings.outdated':
    'These recommendations are for {titles} in {locations}. You have changed the search since then.',
  'settings.specialized': 'Specialised',
  'settings.general': 'General',
  'settings.added': 'Added',
  'settings.addLabel': 'Add {name}',
}
