package com.ssafy.api.service;

import java.util.List;
import java.util.Map;
import java.util.stream.Collectors;

import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import com.ssafy.api.response.ConferenceHistoryRes;
import com.ssafy.db.entity.Conference;
import com.ssafy.db.entity.ConferenceHistory;
import com.ssafy.db.entity.User;
import com.ssafy.db.repository.ConferenceHistoryRepositorySupport;
import com.ssafy.db.repository.ConferenceRepositorySupport;

@Service("historyService")
public class HistoryServiceImpl implements HistoryService {
    @Autowired
    private UserService userService;

    @Autowired
    private ConferenceHistoryRepositorySupport conferenceHistoryRepositorySupport;

    @Autowired
    private ConferenceRepositorySupport conferenceRepositorySupport;

    @Override
    @Transactional(readOnly = true)
    public List<ConferenceHistoryRes> getHistoryList(String userId) {
        User user = userService.getUserByUserId(userId);
        if (user == null) {
            return List.of();
        }

        List<ConferenceHistory> histories = conferenceHistoryRepositorySupport.findByUserId(user.getId());

        // 이력에 등장하는 회의를 id IN 으로 한 번에 로드해 제목을 해석 (row 마다 조회하던 N+1 제거).
        List<Long> conferenceIds = histories.stream()
                .map(ConferenceHistory::getConferenceId)
                .distinct()
                .collect(Collectors.toList());
        Map<Long, String> titleMap = conferenceRepositorySupport.findByIdIn(conferenceIds).stream()
                .collect(Collectors.toMap(Conference::getId, Conference::getTitle));

        return histories.stream()
                .map(history -> ConferenceHistoryRes.builder()
                        .conferenceId(history.getConferenceId())
                        .conferenceTitle(titleMap.getOrDefault(history.getConferenceId(), "알 수 없는 회의"))
                        .action(history.getAction())
                        .insertedTime(history.getInsertedTime())
                        .build())
                .collect(Collectors.toList());
    }
}
