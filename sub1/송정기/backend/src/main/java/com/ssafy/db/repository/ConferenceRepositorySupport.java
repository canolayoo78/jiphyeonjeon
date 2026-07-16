package com.ssafy.db.repository;

import java.util.Collections;
import java.util.List;

import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Repository;

import com.querydsl.core.BooleanBuilder;
import com.querydsl.core.types.Order;
import com.querydsl.core.types.OrderSpecifier;
import com.querydsl.jpa.impl.JPAQueryFactory;
import com.ssafy.db.entity.Conference;
import com.ssafy.db.entity.QConference;

@Repository
public class ConferenceRepositorySupport {
    @Autowired
    private JPAQueryFactory jpaQueryFactory;

    private final QConference qConference = QConference.conference;

    public List<Conference> findConferenceList(String keyword, String sort) {
        BooleanBuilder builder = new BooleanBuilder();
        if (keyword != null && !keyword.isBlank()) {
            builder.and(qConference.title.containsIgnoreCase(keyword)
                    .or(qConference.description.containsIgnoreCase(keyword)));
        }

        OrderSpecifier<?> orderSpecifier = "title".equalsIgnoreCase(sort)
                ? new OrderSpecifier<>(Order.ASC, qConference.title)
                : new OrderSpecifier<>(Order.DESC, qConference.id);

        return jpaQueryFactory.selectFrom(qConference)
                .where(builder)
                .orderBy(orderSpecifier)
                .fetch();
    }

    public Conference findConferenceById(Long conferenceId) {
        return jpaQueryFactory.selectFrom(qConference)
                .where(qConference.id.eq(conferenceId))
                .fetchOne();
    }

    /**
     * 여러 회의를 id IN 으로 한 번에 조회 (N+1 제거).
     */
    public List<Conference> findByIdIn(List<Long> conferenceIds) {
        if (conferenceIds == null || conferenceIds.isEmpty()) {
            return Collections.emptyList();
        }
        return jpaQueryFactory.selectFrom(qConference)
                .where(qConference.id.in(conferenceIds))
                .fetch();
    }
}
