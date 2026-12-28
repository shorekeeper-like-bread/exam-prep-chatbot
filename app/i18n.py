"""Everything the server says to students, in both languages. The code uses the English text; this table holds the Vietnamese one."""

VI = {
    # answers that need no model
    "I don't help with attacking, breaking into or harming anyone else's systems. If you want to learn how to prevent it, or the concepts behind it, I can explain those.":
        "Mình không hướng dẫn việc tấn công, xâm nhập hay gây hại cho người khác. Nếu bạn muốn học về cách phòng chống hoặc khái niệm liên quan thì mình giải thích được.",
    "I only help with studying. Try asking about something in the course documents, for example: \"What are the functions of ICAO?\"":
        "Mình chỉ hỗ trợ việc học thôi. Bạn thử hỏi về nội dung trong đề cương nhé, ví dụ: \"ICAO có những chức năng gì?\"",
    "I can't see a question or any lesson content in this image. Try taking the photo straight on, with good light and readable text, then send it again.":
        "Mình không thấy đề bài hay nội dung bài học trong ảnh này. Bạn thử chụp thẳng, đủ sáng và rõ chữ rồi gửi lại nhé.",
    "Hi! I'm an exam-prep assistant and I answer from the course documents of {n} subjects. Pick a subject so that I search the right documents. "
    "You can ask about a concept, send a photo of an exam paper, or have me explain a multiple-choice question or sum up part of a course.":
        "Chào bạn! Mình là trợ lý ôn thi, trả lời dựa trên đề cương của {n} môn học. Bạn có thể chọn môn để mình tìm đúng tài liệu hơn. "
        "Bạn có thể hỏi khái niệm, gửi ảnh chụp đề, nhờ giải thích câu trắc nghiệm hoặc tóm tắt một phần bài.",
    # refusals and errors
    "Too many people are asking right now. Please come back in a few minutes. Meanwhile you can use Practice or open a Study set, those two never wait.":
        "Đang có quá đông bạn hỏi cùng lúc. Bạn quay lại sau vài phút nhé, trong lúc chờ có thể vào Luyện đề hoặc mở Đề cương trắc nghiệm, hai phần đó không phải chờ.",
    "You are asking a bit fast. Wait about a minute, then try again.": "Bạn hỏi hơi nhanh, chờ khoảng một phút rồi thử lại nhé.",
    "That access code is not right.": "Mã truy cập chưa đúng.",
    "Something went wrong while answering. Please try again.": "Có lỗi khi trả lời, bạn thử lại nhé.",
    "The AI server is not responding. Please try again in a few minutes.": "Máy chủ AI chưa phản hồi. Bạn thử lại sau ít phút nhé.",
    "The images are too large. Please send fewer of them.": "Ảnh quá lớn, bạn gửi ít ảnh hơn nhé.",
    "The image is not valid or is too large.": "Ảnh không hợp lệ hoặc quá lớn.",
    "This subject does not have enough multiple-choice questions yet.": "Môn này chưa có đủ câu trắc nghiệm.",
    "The report box is full. Please message the person who sent you the link.": "Hộp báo sai đã đầy, bạn nhắn cho người gửi link nhé.",
    "It is busy, so \"Think harder\" is off for now. Ask the normal way, or try again in a few minutes.":
        "Đang đông người nên tạm tắt \"Nghĩ kỹ hơn\". Bạn hỏi cách thường, hoặc thử lại sau vài phút nhé.",
    "There is no such subject.": "Không có môn này.",
    "You have not typed a question.": "Bạn chưa nhập câu hỏi.",
    # waiting
    "{n} people are ahead of you, about {m} min until your turn…": "Đang có {n} bạn hỏi trước, khoảng {m} phút nữa tới lượt bạn…",
    "{n} ahead of you, just a moment…": "Đang có {n} bạn hỏi trước, chờ chút nhé…",
    "Someone else just asked this same question, you will get the answer as soon as it is done…": "Có bạn khác vừa hỏi đúng câu này, xong là bạn có luôn…",
    "Thinking it through, this usually takes 1 to 2 minutes, {n} seconds so far…": "Đang nghĩ kỹ, thường mất 1 đến 2 phút, đã {n} giây…",
    "Done thinking, writing the answer…": "Đã nghĩ xong, đang viết câu trả lời…",
    "This one takes too long to think through, answering the normal way…": "Bài này nghĩ quá dài, mình trả lời theo cách thường…",
    "Reading {what}…": "Đang đọc {what}…",
    "Reading {what}, now at question {n}…": "Đang đọc {what}, tới câu thứ {n}…",
    "the image": "ảnh",
    "image {n}": "ảnh {n}",
    "Image {n}": "Ảnh {n}",
    "Reading the question…": "Đang đọc câu hỏi…",
    "Searching the course documents…": "Đang tìm trong đề cương…",
    # multiple choice without a key. Measured on 2026-12-24 with 508 questions: when both ways of solving agree 78% are right, when they differ 45%
    "⚠ The course documents give no key for this one, so the AI solved it. In our test about 8 in 10 were right, please double-check.\n\n":
        "⚠ Đề cương không ghi đáp án, đây là AI tự giải. Đo thử đúng khoảng 8/10 câu, bạn nhớ đối chiếu lại.\n\n",
    "⚠ The course documents give no key, and the AI is torn between **{a}** and **{b}**. It gets more than half of these wrong, please ask your lecturer.\n\n":
        "⚠ Đề cương không ghi đáp án, AI đang phân vân giữa **{a}** và **{b}**. Những câu thế này AI sai hơn một nửa, bạn nên hỏi lại giảng viên.\n\n",
    "The course documents give no key for this question, solving it now…": "Đề cương không ghi đáp án câu này, mình đang tự giải…",
    "**The AI picks: {option}**\n\n": "**Đáp án AI chọn: {option}**\n\n",
    "Writing the explanation…": "Đang viết lời giảng…",
    # sentences written in the student's voice
    "Solve the exercise in the image for me.": "Giải giúp mình bài trong ảnh.",
    "The key says {a}, I picked {b} and got it wrong. Why is {a} right and {b} wrong?": "Đề ghi đáp án {a}, mình chọn {b} nên bị sai. Vì sao {a} đúng còn {b} sai?",
    "this question": "câu này",
    "Solve questions {a} to {b} for me": "Giải giúp mình câu {a} đến {b}",
    "I do at most {n} questions per message. Send \"continue with questions {a} to {b}\" and I will do the rest.":
        "Mỗi lượt mình làm tối đa {n} câu. Bạn nhắn \"làm tiếp câu {a} đến {b}\" để mình làm phần còn lại.",
    "This image has {n} questions, and thinking hard takes 1 to 2 minutes for each. Please name at most {m} of them, for example \"think hard about question {a}\".":
        "Ảnh này có {n} câu, mà nghĩ kỹ mất 1 đến 2 phút mỗi câu. Bạn nhắn rõ tối đa {m} câu nhé, ví dụ \"nghĩ kỹ câu {a}\".",
    # writing quizzes, outlines and study sets
    "Looking at your request…": "Đang xem yêu cầu…",
    "Searching the documents…": "Đang tìm trong tài liệu…",
    "Planning the sections…": "Đang lập dàn ý…",
    "Writing question {k}/{n}…": "Đang soạn câu {k}/{n}…",
    "Writing section {k}/{n}…": "Đang viết mục {k}/{n}…",
    "Writing part {k}/{n}: {part}…": "Đang soạn phần {k}/{n}: {part}…",
    "Someone else is building this same subject, you will get it as soon as it is done…": "Có bạn khác đang soạn đúng môn này, chờ xong là bạn có luôn…",
    "{n} questions from the school's documents, with the key as those documents give it.": "{n} câu lấy từ tài liệu của trường, đáp án theo đúng tài liệu ghi.",
    "This subject has few questions with a key, so the AI wrote some from the documents and checked them itself. They can still be wrong.":
        "Môn này có ít câu có sẵn đáp án nên AI soạn câu từ tài liệu rồi tự soát, vẫn có thể sai.",
    "I can't find \"{topic}\" in the documents of {subject}, so I won't write anything rather than make it up. Try another name for the topic.":
        "Mình không tìm thấy phần \"{topic}\" trong tài liệu môn {subject}, nên không soạn để khỏi bịa. Bạn thử ghi tên chủ đề khác nhé.",
    "I can't find \"{topic}\" in the documents, so I won't write anything rather than make it up. Try the name of the topic instead of a chapter number, or another subject.":
        "Mình không tìm thấy phần \"{topic}\" trong tài liệu, nên không soạn để khỏi bịa. Bạn thử ghi tên chủ đề thay cho số chương, hoặc chọn môn khác nhé.",
    "The documents of {subject} do not have enough readable text to build a study set.": "Tài liệu môn {subject} không có đủ chữ đọc được để soạn đề cương trắc nghiệm.",
    "I tried, but no question passed the check against the documents, so I am not showing any. Try a broader topic.":
        "Mình đã thử nhưng không câu nào đạt khi soát với tài liệu, nên không đưa ra. Bạn thử chủ đề rộng hơn nhé.",
    "Only {k} of {n} questions are clearly backed by the documents. The others failed the check, so I left them out.":
        "Mình chỉ soạn được {k}/{n} câu có căn cứ rõ trong tài liệu, các câu còn lại không đạt khi soát nên đã bỏ.",
    "The documents do not have enough on this to write an outline. Try a broader topic.": "Tài liệu không có đủ nội dung để lập đề cương phần này. Bạn thử chủ đề rộng hơn nhé.",
    "{n} subjects match the name you wrote: {names}. Send the exact name, or pick the subject.": "Có {n} môn khớp với tên bạn ghi: {names}. Bạn nhắn lại đúng tên môn, hoặc chọn môn nhé.",
    "Which subject is it? For example \"make a 10-question quiz on Thuế\" or \"write an outline of chapter 2 of Marketing căn bản\".":
        "Bạn cho mình biết môn nào nhé, ví dụ \"soạn 10 câu trắc nghiệm môn Thuế\" hoặc \"soạn đề cương chương 2 môn Marketing căn bản\".",
    "Study sets are made one subject at a time. Which subject is it? For example \"make a study set for Thuế\".":
        "Đề cương trắc nghiệm soạn theo từng môn. Bạn cho mình biết môn nào nhé, ví dụ \"soạn đề cương trắc nghiệm môn Thuế\".",
}


def tr(lang, text, **values):
    s = VI[text] if lang == "vi" else text
    return s.format(**values) if values else s
