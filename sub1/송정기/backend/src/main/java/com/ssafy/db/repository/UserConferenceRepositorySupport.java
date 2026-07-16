package com.ssafy.db.repository;

import java.util.Collections;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Repository;

import com.querydsl.core.Tuple;
import com.querydsl.jpa.impl.JPAQueryFactory;
import com.ssafy.db.entity.QUserConference;

@Repository
public class UserConferenceRepositorySupport {
    @Autowired
    private JPAQueryFactory jpaQueryFactory;

    private final QUserConference qUserConference = QUserConference.userConference;

    /**
     * 여러 회의의 참여자 수를 GROUP BY 한 번에 집계 (N+1 제거).
     */
    public Map<Long, Integer> countByConferenceIds(List<Long> conferenceIds) {
        if (conferenceIds == null || conferenceIds.isEmpty()) {
            return Collections.emptyMap();
        }
        List<Tuple> rows = jpaQueryFactory
                .select(qUserConference.conferenceId, qUserConference.count())
                .from(qUserConference)
                .where(qUserConference.conferenceId.in(conferenceIds))
                .groupBy(qUserConference.conferenceId)
                .fetch();

        Map<Long, Integer> result = new HashMap<>();
        for (Tuple row : rows) {
            Long count = row.get(qUserConference.count());
            result.put(row.get(qUserConference.conferenceId), count == null ? 0 : count.intValue());
        }
        return result;
    }

    /**
     * 단일 회의의 참여자 수 집계.
     */
    public int countByConferenceId(Long conferenceId) {
        Long count = jpaQueryFactory
                .select(qUserConference.count())
                .from(qUserConference)
                .where(qUserConference.conferenceId.eq(conferenceId))
                .fetchOne();
        return count == null ? 0 : count.intValue();
    }
}
